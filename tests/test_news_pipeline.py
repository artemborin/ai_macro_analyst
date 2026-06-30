import tempfile
import unittest
import json
from datetime import UTC, datetime
from pathlib import Path

import yaml

from src.data.news.cli import main as cli_main
from src.data.news.pipeline import NewsItem, build_digest, classify_items, dedupe_items, parse_feed_entries
from src.data.news.rules import load_rules, validate_rules


class NewsPipelineTests(unittest.TestCase):
    def test_rule_validation_and_hormuz_typo(self):
        errors = validate_rules(Path("docs/news/rules.yaml"))
        self.assertEqual(errors, [])

        rules = {rule.id: rule for rule in load_rules(Path("docs/news/rules.yaml"))}
        self.assertIn("strait_of_hormuz", rules)
        self.assertIn("strip of hormuz", rules["strait_of_hormuz"].include_terms)

    def test_dedupe_prefers_canonical_url(self):
        items = [
            _item("Oil tanker attack lifts crude", url="https://example.com/a"),
            _item("Oil tanker attack lifts crude again", url="https://example.com/a"),
            _item("Different story", url="https://example.com/b"),
        ]

        deduped = dedupe_items(items)

        self.assertEqual([item.url for item in deduped], ["https://example.com/a", "https://example.com/b"])

    def test_dedupe_removes_syndicated_title_copies(self):
        items = [
            _item("Private Credit Is Still a Hot Asset for Bond Investors Buying Debt - Bloomberg.com", url="https://example.com/a"),
            _item("Private credit is still a hot asset for bond investors buying debt - Crain Currency", url="https://example.com/b"),
            _item("Different private credit story", url="https://example.com/c"),
        ]

        deduped = dedupe_items(items)

        self.assertEqual([item.url for item in deduped], ["https://example.com/a", "https://example.com/c"])

    def test_classify_items_and_digest_schema(self):
        items = [
            _item(
                "Reports warn of Strip of Hormuz oil transit risk",
                summary="Shipping groups cite gulf oil shipping disruption risk.",
                feed_weight=3,
            ),
            _item("Sports headline", summary="No macro signal here."),
        ]

        classified, dropped = classify_items(items, rules_path=Path("docs/news/rules.yaml"), min_score=5)
        digest = build_digest(
            classified,
            as_of_date="2026-05-22",
            lookback_hours=48,
            max_items=12,
            dropped_counts=dropped,
        )

        self.assertEqual(len(classified), 1)
        self.assertEqual(classified[0]["matched_rules"][0]["id"], "strait_of_hormuz")
        self.assertEqual(digest["as_of_date"], "2026-05-22")
        self.assertEqual(digest["top_items"][0]["matched_rules"], ["strait_of_hormuz"])
        self.assertIn("geopolitical_oil_shock", digest["topic_summary"])
        self.assertEqual(digest["dropped_counts"]["no_rule_match"], 1)

    def test_private_credit_stress_requires_anchor_and_stress_term(self):
        items = [
            _item(
                "Blackstone caps withdrawals at flagship private credit fund",
                summary="Redemption requests exceeded the quarterly cap, pointing to liquidity strain.",
                feed_weight=3,
            ),
            _item(
                "From stress to opportunity: India's private credit market enters its moment",
                summary="Managers describe structural opportunity and long-term demand.",
                feed_weight=3,
            ),
            _item(
                "Direct lending issuance falls as fundraising slows sharply",
                summary="Private lenders report weaker dealmaking and a softer refinancing market.",
                feed_weight=3,
            ),
        ]

        classified, dropped = classify_items(items, rules_path=Path("docs/news/rules.yaml"), min_score=5)

        titles = {item["title"]: item for item in classified}
        self.assertIn("Blackstone caps withdrawals at flagship private credit fund", titles)
        self.assertIn("Direct lending issuance falls as fundraising slows sharply", titles)
        self.assertNotIn("From stress to opportunity: India's private credit market enters its moment", titles)
        self.assertEqual(dropped["no_rule_match"], 1)
        self.assertEqual(titles["Blackstone caps withdrawals at flagship private credit fund"]["topics"], ["private_credit_stress"])

    def test_stdlib_rss_parser_fallback_shape(self):
        content = b"""<?xml version="1.0"?>
        <rss><channel><item>
          <title>Oil tanker attack raises market concern</title>
          <link>https://example.com/oil</link>
          <description>Strait of Hormuz shipping risk</description>
          <pubDate>Fri, 22 May 2026 10:00:00 GMT</pubDate>
        </item></channel></rss>"""

        entries = parse_feed_entries(content)

        self.assertEqual(entries[0]["title"], "Oil tanker attack raises market concern")
        self.assertEqual(entries[0]["link"], "https://example.com/oil")

    def test_rule_cli_crud(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rules_path = Path(tmpdir) / "rules.yaml"
            rules_path.write_text("rules: []\n")

            add_result = cli_main(
                [
                    "rules",
                    "add",
                    "--rules-path",
                    str(rules_path),
                    "--id",
                    "test_rule",
                    "--topic",
                    "test_topic",
                    "--priority",
                    "3",
                    "--include-term",
                    "macro shock",
                    "--impact-channel",
                    "risk_appetite",
                    "--affected-sector",
                    "high_yield",
                    "--rationale",
                    "Test rule",
                ]
            )
            self.assertEqual(add_result, 0)
            self.assertEqual(cli_main(["rules", "validate", "--rules-path", str(rules_path)]), 0)

            self.assertEqual(
                cli_main(["rules", "update", "test_rule", "--rules-path", str(rules_path), "--priority", "4"]),
                0,
            )
            data = yaml.safe_load(rules_path.read_text())
            self.assertEqual(data["rules"][0]["priority"], 4)

            self.assertEqual(cli_main(["rules", "disable", "test_rule", "--rules-path", str(rules_path)]), 0)
            data = yaml.safe_load(rules_path.read_text())
            self.assertFalse(data["rules"][0]["enabled"])

            self.assertEqual(cli_main(["rules", "delete", "test_rule", "--rules-path", str(rules_path)]), 0)
            data = yaml.safe_load(rules_path.read_text())
            self.assertEqual(data["rules"], [])

    def test_digest_cli_from_raw_artifact(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir) / "news"
            raw_dir = output_dir / "raw"
            raw_dir.mkdir(parents=True)
            raw_path = raw_dir / "news_items_2026-05-22.jsonl"
            raw_path.write_text(
                json.dumps(
                    _item(
                        "Oil tanker attack near Strait of Hormuz",
                        summary="Gulf oil shipping routes face disruption.",
                        feed_weight=3,
                    ).to_dict()
                )
                + "\n"
            )

            result = cli_main(
                [
                    "digest",
                    "--raw-path",
                    str(raw_path),
                    "--output-dir",
                    str(output_dir),
                    "--date",
                    "2026-05-22",
                ]
            )

            self.assertEqual(result, 0)
            digest_path = output_dir / "digests" / "macro_news_digest_2026-05-22.yaml"
            digest = yaml.safe_load(digest_path.read_text())
            self.assertEqual(digest["top_items"][0]["matched_rules"], ["strait_of_hormuz"])


def _item(title, summary="", url="https://example.com/story", feed_weight=1):
    return NewsItem(
        id=title.replace(" ", "_")[:16],
        published_at=datetime(2026, 5, 22, tzinfo=UTC).isoformat(),
        source="fixture",
        title=title,
        summary=summary,
        url=url,
        feed_id="fixture_feed",
        fetched_at=datetime(2026, 5, 22, tzinfo=UTC).isoformat(),
        feed_weight=feed_weight,
    )


if __name__ == "__main__":
    unittest.main()
