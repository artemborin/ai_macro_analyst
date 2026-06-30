"""Fetch, classify, and summarize macro-relevant RSS news."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

import requests
import yaml
from bs4 import BeautifulSoup
from xml.etree import ElementTree

from src.data.news.rules import NewsRule, load_rules


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FEEDS_PATH = PROJECT_ROOT / "docs" / "news" / "feeds.yaml"
DEFAULT_RULES_PATH = PROJECT_ROOT / "docs" / "news" / "rules.yaml"
DEFAULT_NEWS_DIR = PROJECT_ROOT / "data" / "news"


@dataclass
class NewsItem:
    id: str
    published_at: str | None
    source: str
    title: str
    summary: str
    url: str
    feed_id: str
    fetched_at: str
    feed_weight: int = 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "published_at": self.published_at,
            "source": self.source,
            "title": self.title,
            "summary": self.summary,
            "url": self.url,
            "feed_id": self.feed_id,
            "fetched_at": self.fetched_at,
            "feed_weight": self.feed_weight,
        }


def load_feeds(path: Path = DEFAULT_FEEDS_PATH) -> list[dict[str, Any]]:
    with path.open() as f:
        data = yaml.safe_load(f) or {}
    feeds = data.get("feeds", [])
    if not isinstance(feeds, list):
        raise ValueError(f"{path}: expected top-level 'feeds' list")
    return [feed for feed in feeds if feed.get("enabled", True)]


def fetch_rss_items(
    feeds_path: Path = DEFAULT_FEEDS_PATH,
    lookback_hours: int = 48,
    now: datetime | None = None,
    timeout: int = 20,
) -> tuple[list[NewsItem], dict[str, int]]:
    now = now or datetime.now(UTC)
    fetched_at = now.isoformat()
    cutoff = now - timedelta(hours=lookback_hours)
    items: list[NewsItem] = []
    dropped = Counter()

    for feed in load_feeds(feeds_path):
        try:
            response = requests.get(feed["url"], timeout=timeout, headers={"User-Agent": "macro-analyst-news/1.0"})
            response.raise_for_status()
        except Exception:
            dropped["fetch_error"] += 1
            continue

        for entry in parse_feed_entries(response.content):
            published = _entry_datetime(entry)
            if published and published < cutoff:
                dropped["outside_lookback"] += 1
                continue
            item = _entry_to_item(entry, feed, fetched_at)
            if not item.title or not item.url:
                dropped["missing_required_fields"] += 1
                continue
            items.append(item)

    return dedupe_items(items), dict(dropped)


def parse_feed_entries(content: bytes) -> list[Any]:
    """Parse feed entries with feedparser when available, else RSS XML fallback."""
    try:
        import feedparser
    except ImportError:
        return _parse_rss_xml_entries(content)

    parsed = feedparser.parse(content)
    return list(parsed.entries)


def classify_items(
    items: list[NewsItem],
    rules_path: Path = DEFAULT_RULES_PATH,
    min_score: int = 5,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    rules = [rule for rule in load_rules(rules_path) if rule.enabled]
    classified: list[dict[str, Any]] = []
    dropped = Counter()

    for item in items:
        matches = [_match_rule(item, rule) for rule in rules]
        matches = [match for match in matches if match is not None]
        if not matches:
            dropped["no_rule_match"] += 1
            continue

        score = item.feed_weight + max(match["priority"] for match in matches) + sum(
            len(match["matched_terms"]) for match in matches
        )
        if score < min_score:
            dropped["below_min_score"] += 1
            continue

        classified.append(
            {
                **item.to_dict(),
                "score": score,
                "matched_rules": matches,
                "topics": sorted({match["topic"] for match in matches}),
                "impact_channels": sorted(
                    {channel for match in matches for channel in match["impact_channels"]}
                ),
                "affected_sectors": sorted(
                    {sector for match in matches for sector in match["affected_sectors"]}
                ),
            }
        )

    classified.sort(key=lambda item: (item["score"], item.get("published_at") or ""), reverse=True)
    return classified, dict(dropped)


def build_digest(
    classified_items: list[dict[str, Any]],
    as_of_date: str,
    lookback_hours: int,
    max_items: int = 12,
    dropped_counts: dict[str, int] | None = None,
) -> dict[str, Any]:
    top_items = classified_items[:max_items]
    topic_summary: dict[str, dict[str, Any]] = {}

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in top_items:
        for topic in item["topics"]:
            grouped[topic].append(item)

    for topic, items in sorted(grouped.items()):
        channels = Counter(channel for item in items for channel in item["impact_channels"])
        sectors = Counter(sector for item in items for sector in item["affected_sectors"])
        topic_summary[topic] = {
            "item_count": len(items),
            "top_impact_channels": [name for name, _count in channels.most_common(5)],
            "top_affected_sectors": [name for name, _count in sectors.most_common(5)],
        }

    return {
        "as_of_date": as_of_date,
        "generated_at": datetime.now(UTC).isoformat(),
        "lookback_hours": lookback_hours,
        "top_items": [_digest_item(item) for item in top_items],
        "topic_summary": topic_summary,
        "dropped_counts": dropped_counts or {},
        "rule_hits": _rule_hits(top_items),
    }


def run_pipeline(
    feeds_path: Path = DEFAULT_FEEDS_PATH,
    rules_path: Path = DEFAULT_RULES_PATH,
    output_dir: Path = DEFAULT_NEWS_DIR,
    lookback_hours: int = 48,
    max_items: int = 12,
    min_score: int = 5,
    now: datetime | None = None,
) -> tuple[Path, Path, dict[str, Any]]:
    now = now or datetime.now(UTC)
    items, fetch_drops = fetch_rss_items(feeds_path=feeds_path, lookback_hours=lookback_hours, now=now)
    classified, classify_drops = classify_items(items, rules_path=rules_path, min_score=min_score)
    dropped = dict(Counter(fetch_drops) + Counter(classify_drops))
    as_of_date = now.date().isoformat()
    digest = build_digest(classified, as_of_date, lookback_hours, max_items=max_items, dropped_counts=dropped)

    raw_path = output_dir / "raw" / f"news_items_{as_of_date}.jsonl"
    digest_path = output_dir / "digests" / f"macro_news_digest_{as_of_date}.yaml"
    write_raw_items(raw_path, [item.to_dict() for item in items])
    write_digest(digest_path, digest)
    return raw_path, digest_path, digest


def fetch_to_file(
    feeds_path: Path = DEFAULT_FEEDS_PATH,
    output_dir: Path = DEFAULT_NEWS_DIR,
    lookback_hours: int = 48,
    now: datetime | None = None,
) -> tuple[Path, list[dict[str, Any]], dict[str, int]]:
    now = now or datetime.now(UTC)
    items, dropped = fetch_rss_items(feeds_path=feeds_path, lookback_hours=lookback_hours, now=now)
    as_of_date = now.date().isoformat()
    raw_path = output_dir / "raw" / f"news_items_{as_of_date}.jsonl"
    item_dicts = [item.to_dict() for item in items]
    write_raw_items(raw_path, item_dicts)
    return raw_path, item_dicts, dropped


def digest_from_raw(
    raw_path: Path,
    rules_path: Path = DEFAULT_RULES_PATH,
    output_dir: Path = DEFAULT_NEWS_DIR,
    date: str | None = None,
    lookback_hours: int = 48,
    max_items: int = 12,
    min_score: int = 5,
) -> tuple[Path, dict[str, Any]]:
    item_dicts = read_raw_items(raw_path)
    items = [NewsItem(**item) for item in item_dicts]
    classified, dropped = classify_items(items, rules_path=rules_path, min_score=min_score)
    as_of_date = date or _date_from_raw_path(raw_path)
    digest = build_digest(classified, as_of_date, lookback_hours, max_items=max_items, dropped_counts=dropped)
    digest_path = output_dir / "digests" / f"macro_news_digest_{as_of_date}.yaml"
    write_digest(digest_path, digest)
    return digest_path, digest


def write_raw_items(path: Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        for item in items:
            f.write(json.dumps(item, sort_keys=True) + "\n")


def read_raw_items(path: Path) -> list[dict[str, Any]]:
    with path.open() as f:
        return [json.loads(line) for line in f if line.strip()]


def write_digest(path: Path, digest: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as f:
        yaml.safe_dump(digest, f, sort_keys=False, allow_unicode=True)


def dedupe_items(items: list[NewsItem]) -> list[NewsItem]:
    seen: set[str] = set()
    result: list[NewsItem] = []
    for item in items:
        keys = _dedupe_keys(item)
        if any(key in seen for key in keys):
            continue
        seen.update(keys)
        result.append(item)
    return result


def _entry_to_item(entry: Any, feed: dict[str, Any], fetched_at: str) -> NewsItem:
    url = _canonical_url(str(_entry_value(entry, "link")))
    title = _clean_text(str(_entry_value(entry, "title")))
    summary = _clean_text(str(_entry_value(entry, "summary")))
    source = _entry_source(entry, feed)
    item_id = hashlib.sha256(f"{url or title}|{feed['id']}".encode()).hexdigest()[:16]
    published = _entry_datetime(entry)
    return NewsItem(
        id=item_id,
        published_at=published.isoformat() if published else None,
        source=source,
        title=title,
        summary=summary,
        url=url,
        feed_id=str(feed["id"]),
        fetched_at=fetched_at,
        feed_weight=int(feed.get("weight", 1)),
    )


def _parse_rss_xml_entries(content: bytes) -> list[dict[str, str]]:
    root = ElementTree.fromstring(content)
    entries: list[dict[str, str]] = []
    for item in root.findall(".//item"):
        entries.append(
            {
                "title": _xml_text(item, "title"),
                "link": _xml_text(item, "link"),
                "summary": _xml_text(item, "description"),
                "published": _xml_text(item, "pubDate"),
            }
        )
    return entries


def _xml_text(item: ElementTree.Element, tag: str) -> str:
    child = item.find(tag)
    if child is None or child.text is None:
        return ""
    return child.text


def _entry_datetime(entry: Any) -> datetime | None:
    for attr in ("published", "updated", "created"):
        value = _entry_value(entry, attr)
        if not value:
            continue
        try:
            parsed = parsedate_to_datetime(value)
        except (TypeError, ValueError):
            continue
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC)
    return None


def _entry_source(entry: Any, feed: dict[str, Any]) -> str:
    source = _entry_value(entry, "source")
    if isinstance(source, dict) and source.get("title"):
        return str(source["title"])
    return str(feed.get("source") or feed.get("name") or feed["id"])


def _entry_value(entry: Any, name: str) -> Any:
    if isinstance(entry, dict):
        return entry.get(name, "")
    return getattr(entry, name, "")


def _canonical_url(url: str) -> str:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    if "url" in query:
        return unquote(query["url"][0])
    if "q" in query and parsed.netloc.endswith("google.com"):
        return unquote(query["q"][0])
    return url


def _clean_text(value: str) -> str:
    text = BeautifulSoup(value, "html.parser").get_text(" ")
    return re.sub(r"\s+", " ", text).strip()


def _dedupe_keys(item: NewsItem) -> set[str]:
    keys: set[str] = set()
    if item.url:
        keys.add(f"url:{item.url.lower()}")
    title = _title_dedupe_text(item.title)
    if title:
        keys.add(f"title:{title}")
    return keys or {f"id:{item.id}"}


def _title_dedupe_text(title: str) -> str:
    normalized = _normalize_text(title)
    # Google News titles commonly append " - Publisher"; remove it so
    # syndicated copies with different URLs do not count as separate stories.
    normalized = re.sub(r"\s+-\s+[^-]{2,80}$", "", normalized)
    return normalized


def _match_rule(item: NewsItem, rule: NewsRule) -> dict[str, Any] | None:
    haystack = _normalize_text(f"{item.title} {item.summary}")
    if any(_normalize_text(term) in haystack for term in rule.exclude_terms):
        return None
    if any(_normalize_text(term) not in haystack for term in rule.required_terms):
        return None
    matched_terms = [term for term in rule.include_terms if _normalize_text(term) in haystack]
    if not matched_terms:
        return None
    matched_terms = list(dict.fromkeys([*rule.required_terms, *matched_terms]))
    return {
        "id": rule.id,
        "topic": rule.topic,
        "priority": rule.priority,
        "matched_terms": matched_terms,
        "impact_channels": rule.impact_channels,
        "affected_sectors": rule.affected_sectors,
        "rationale": rule.rationale,
    }


def _normalize_text(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold()).strip()


def _digest_item(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": item["title"],
        "source": item["source"],
        "published_at": item["published_at"],
        "url": item["url"],
        "score": item["score"],
        "topics": item["topics"],
        "impact_channels": item["impact_channels"],
        "affected_sectors": item["affected_sectors"],
        "matched_rules": [match["id"] for match in item["matched_rules"]],
        "evidence": item["summary"],
    }


def _rule_hits(items: list[dict[str, Any]]) -> dict[str, int]:
    counts = Counter(match["id"] for item in items for match in item["matched_rules"])
    return dict(sorted(counts.items()))


def _date_from_raw_path(path: Path) -> str:
    match = re.search(r"news_items_(\d{4}-\d{2}-\d{2})\.jsonl$", path.name)
    if not match:
        return datetime.now(UTC).date().isoformat()
    return match.group(1)
