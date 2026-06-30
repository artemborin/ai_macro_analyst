"""Pull and parse central bank RSS feeds (Fed + ECB).

Fetches new items since the last pull, extracts full text from linked
pages, and saves structured YAML to data/rss/.
"""

import sys
import time
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from io import StringIO
from pathlib import Path
from xml.etree import ElementTree

import requests
import yaml
from bs4 import BeautifulSoup

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RSS_DIR = PROJECT_ROOT / "data" / "rss"

FED_FEEDS = {
    "https://www.federalreserve.gov/feeds/press_monetary.xml": "monetary_policy",
    "https://www.federalreserve.gov/feeds/speeches.xml": "speech",
}

ECB_FEED = "https://www.ecb.europa.eu/rss/press.html"

REQUEST_TIMEOUT = 20
FETCH_DELAY = 1.0


def _get(url: str) -> requests.Response:
    resp = requests.get(url, timeout=REQUEST_TIMEOUT, headers={"User-Agent": "macro-analyst/1.0"})
    resp.raise_for_status()
    return resp


def _parse_rss(raw: bytes) -> list[dict]:
    xml_bytes = raw.lstrip(b"\xef\xbb\xbf")
    root = ElementTree.fromstring(xml_bytes)
    items = []
    for item in root.iter("item"):
        entry = {}
        for field in ("title", "link", "guid", "description", "category", "pubDate"):
            el = item.find(field)
            if el is not None and el.text:
                entry[field] = el.text.strip()
        if "pubDate" in entry:
            try:
                entry["published"] = parsedate_to_datetime(entry["pubDate"]).isoformat()
                entry["date"] = parsedate_to_datetime(entry["pubDate"]).strftime("%Y-%m-%d")
            except Exception:
                pass
        items.append(entry)
    return items


def _classify_fed_item(item: dict, feed_type: str) -> str:
    title = item.get("title", "").lower()
    if feed_type == "speech":
        return "speech"
    if "minutes" in title:
        return "fomc_minutes"
    if "fomc statement" in title:
        return "fomc_statement"
    if "discount rate" in title:
        return "discount_rate"
    return "press_release"


def _extract_fed_speaker(title: str) -> str | None:
    if "," in title:
        return title.split(",")[0].strip()
    return None


def _fetch_fed_full_text(url: str) -> str | None:
    try:
        resp = _get(url)
        soup = BeautifulSoup(resp.text, "html.parser")
        for div in soup.find_all("div", class_=True):
            classes = div.get("class", [])
            if "col-xs-12" in classes and "col-sm-8" in classes and "col-md-8" in classes:
                if "heading" not in classes:
                    return div.get_text(strip=True)
        return None
    except Exception:
        return None


def _classify_ecb_item(item: dict) -> str:
    title = item.get("title", "").lower()
    link = item.get("link", "").lower()
    if "monetary policy decisions" in title or "interest rate" in title:
        return "monetary_policy_decision"
    if "governing council" in title and "decisions" in title:
        return "governing_council_decisions"
    if "/press/key/" in link or any(name in title for name in [
        "lagarde", "lane", "schnabel", "de guindos", "elderson", "panetta",
        "cipollone", "buch",
    ]):
        return "speech"
    if "press conference" in title:
        return "press_conference"
    return "press_release"


def _extract_ecb_speaker(title: str) -> str | None:
    if ":" in title:
        return title.split(":")[0].strip()
    return None


def _fetch_ecb_full_text(url: str) -> str | None:
    if url.endswith(".pdf"):
        return None
    try:
        resp = _get(url)
        soup = BeautifulSoup(resp.text, "html.parser")
        sections = soup.find_all("div", class_="section")
        if sections:
            largest = max(sections, key=lambda s: len(s.get_text()))
            text = largest.get_text(strip=True)
            if len(text) > 100:
                return text
        return None
    except Exception:
        return None


def _load_last_pull(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with open(path) as f:
        data = yaml.safe_load(f)
    if not data or "items" not in data:
        return set()
    return {item.get("url", "") for item in data["items"]}


def pull_fed(since_days: int = 30, fetch_text: bool = True) -> dict:
    cutoff = datetime.now(UTC) - timedelta(days=since_days)
    all_items = []
    seen_urls: set[str] = set()

    for feed_url, feed_type in FED_FEEDS.items():
        try:
            resp = _get(feed_url)
            raw_items = _parse_rss(resp.content)
        except Exception as e:
            print(f"  Failed to fetch {feed_url}: {e}", file=sys.stderr)
            continue

        for raw in raw_items:
            if "published" not in raw:
                continue
            try:
                pub = datetime.fromisoformat(raw["published"])
                if pub < cutoff:
                    continue
            except Exception:
                continue

            url = raw.get("link", "")
            if url in seen_urls:
                continue
            seen_urls.add(url)

            item_type = _classify_fed_item(raw, feed_type)
            item = {
                "date": raw.get("date"),
                "type": item_type,
                "title": raw.get("title"),
                "url": url,
                "description": raw.get("description"),
            }

            if item_type == "speech":
                speaker = _extract_fed_speaker(raw.get("title", ""))
                if speaker:
                    item["speaker"] = speaker

            if fetch_text and url:
                print(f"    Fetching text: {url}")
                text = _fetch_fed_full_text(url)
                if text:
                    item["full_text"] = text
                time.sleep(FETCH_DELAY)

            all_items.append(item)

    all_items.sort(key=lambda x: x.get("date", ""), reverse=True)

    return {
        "source": "federal_reserve",
        "fetched_at": datetime.now(UTC).isoformat(),
        "item_count": len(all_items),
        "items": all_items,
    }


def pull_ecb(since_days: int = 30, fetch_text: bool = True) -> dict:
    cutoff = datetime.now(UTC) - timedelta(days=since_days)
    all_items = []

    try:
        resp = _get(ECB_FEED)
        raw_items = _parse_rss(resp.content)
    except Exception as e:
        print(f"  Failed to fetch ECB feed: {e}", file=sys.stderr)
        return {"source": "ecb", "fetched_at": datetime.now(UTC).isoformat(), "item_count": 0, "items": []}

    for raw in raw_items:
        if "published" not in raw:
            continue
        try:
            pub = datetime.fromisoformat(raw["published"])
            if pub < cutoff:
                continue
        except Exception:
            continue

        url = raw.get("link", "")
        item_type = _classify_ecb_item(raw)
        item = {
            "date": raw.get("date"),
            "type": item_type,
            "title": raw.get("title"),
            "url": url,
        }

        if item_type == "speech":
            speaker = _extract_ecb_speaker(raw.get("title", ""))
            if speaker:
                item["speaker"] = speaker

        if fetch_text and url:
            print(f"    Fetching text: {url}")
            text = _fetch_ecb_full_text(url)
            if text:
                item["full_text"] = text
            time.sleep(FETCH_DELAY)

        all_items.append(item)

    all_items.sort(key=lambda x: x.get("date", ""), reverse=True)

    return {
        "source": "ecb",
        "fetched_at": datetime.now(UTC).isoformat(),
        "item_count": len(all_items),
        "items": all_items,
    }


def save_pull(data: dict, filename: str) -> Path:
    RSS_DIR.mkdir(parents=True, exist_ok=True)
    path = RSS_DIR / filename
    with open(path, "w") as f:
        yaml.dump(data, f, default_flow_style=False, sort_keys=False, allow_unicode=True, width=120)
    return path


def main():
    today = datetime.today().strftime("%Y-%m-%d")

    print("Pulling Fed RSS feeds...")
    fed_data = pull_fed()
    fed_path = save_pull(fed_data, f"fed_{today}.yaml")
    print(f"  Saved {fed_data['item_count']} items to {fed_path}")

    print("Pulling ECB RSS feed...")
    ecb_data = pull_ecb()
    ecb_path = save_pull(ecb_data, f"ecb_{today}.yaml")
    print(f"  Saved {ecb_data['item_count']} items to {ecb_path}")


if __name__ == "__main__":
    main()
