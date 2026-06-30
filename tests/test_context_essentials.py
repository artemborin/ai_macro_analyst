import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

import yaml

from src.agents import market_synthesizer, news_context, stance_updater
from src.agents.prompt_context import STRONG_WARNING_CHARS, WARNING_CHARS, build_prompt_metadata, save_prompt_manifest


class ContextEssentialsTests(unittest.TestCase):
    def test_narrative_essentials_include_source_and_exclude_bulky_fields(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            narratives = root / "docs" / "narratives"
            _write_yaml(
                narratives / "test_narrative.yaml",
                {
                    "name": "test_narrative",
                    "type": "rates",
                    "description": "A test narrative.",
                    "trigger_conditions": ["treasury_2y rising"],
                    "confirming_signals": ["Fed rhetoric hawkish"],
                    "credit_sectors_affected": {"negative": ["real_estate"]},
                    "scenarios_to_generate": [{"name": "rates stay high"}],
                    "indicators_to_watch": ["treasury_2y"],
                    "historical_precedents": ["large omitted block"],
                    "data_gaps": ["omitted"],
                },
            )

            with _patch_project_root(root):
                text, paths, count = market_synthesizer._load_essentials_dir(
                    narratives,
                    market_synthesizer.NARRATIVE_FIELDS,
                )

        self.assertEqual(count, 1)
        self.assertEqual(paths, ["docs/narratives/test_narrative.yaml"])
        self.assertIn("source_file: docs/narratives/test_narrative.yaml", text)
        self.assertIn("trigger_conditions", text)
        self.assertIn("scenarios_to_generate", text)
        self.assertNotIn("historical_precedents", text)
        self.assertNotIn("data_gaps", text)

    def test_concept_essentials_include_spread_compression_core_fields(self):
        root = Path.cwd()
        text, paths, count = market_synthesizer._load_essentials_dir(
            root / "examples" / "pipeline" / "toy" / "docs" / "concepts",
            market_synthesizer.CONCEPT_FIELDS,
        )

        self.assertGreaterEqual(count, 1)
        self.assertIn("examples/pipeline/toy/docs/concepts/market_regime.yaml", paths)
        self.assertIn("source_file: examples/pipeline/toy/docs/concepts/market_regime.yaml", text)
        self.assertIn("hy_oas", text)
        self.assertIn("thresholds", text)
        self.assertIn("dimensions", text)
        self.assertIn("credit_transmission_channels", text)
        self.assertNotIn("[... truncated", text)

    def test_market_prompt_uses_essentials_and_source_paths(self):
        root = Path.cwd()
        example_root = root / "examples" / "pipeline" / "toy"
        message, metadata = market_synthesizer.build_user_message_with_metadata(
            example_root / "stance" / "stance_current.yaml",
            example_root / "stats" / "stats_2026-06-05.yaml",
            example_root / "docs" / "narratives",
            example_root / "docs" / "concepts",
            example_root / "news_context" / "news_context_current.yaml",
        )

        self.assertLess(len(message), 80_000)
        self.assertIn("## Common agent guidance", message)
        self.assertIn("Credit ETF Prices Are Not Credit Spreads", message)
        self.assertIn("## Narrative essentials", message)
        self.assertIn("source_file: examples/pipeline/toy/docs/narratives/credit_risk_off.yaml", message)
        self.assertIn("source_file: examples/pipeline/toy/docs/concepts/market_regime.yaml", message)
        self.assertIn("docs/agent_guidance/common_mistakes.md", metadata["source_paths"])
        self.assertIn("Full narrative files are context-heavy", message)
        self.assertEqual(metadata["context"]["narratives"]["mode"], "essentials")
        self.assertEqual(metadata["context"]["concepts"]["mode"], "essentials")

    def test_toy_historical_data_builds_stats_without_real_data_dir(self):
        from src.data.data_manager import DataManager
        from src.data.market_stats import build_stats

        root = Path.cwd() / "examples" / "pipeline" / "toy"
        stats = build_stats(
            DataManager(data_dir=root / "historical"),
            snapshot_path=root / "snapshots" / "snapshot_2026-06-05.yaml",
            run_date="2026-06-07",
        )

        self.assertEqual(stats["as_of"], "2026-06-05")
        self.assertEqual(stats["data_freshness"]["status"], "holiday_carry_forward")
        self.assertIn("hy_oas", stats["series"])
        self.assertIn("all_in_hy_cost", stats["series"])

    def test_common_guidance_is_injected_into_stance_and_news_messages(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            guidance_path = root / "docs/agent_guidance/common_mistakes.md"
            guidance_path.parent.mkdir(parents=True)
            guidance_path.write_text("# Common Agent Mistakes\n\n## Credit ETF Prices Are Not Credit Spreads\n")

            stance_path = root / "data/stance/stance_current.yaml"
            fed_path = root / "data/rss/fed_2026-05-25.yaml"
            ecb_path = root / "data/rss/ecb_2026-05-25.yaml"
            _write_yaml(stance_path, {"fed": {"bias": "neutral"}, "ecb": {"bias": "neutral"}})
            _write_yaml(fed_path, {"items": []})
            _write_yaml(ecb_path, {"items": []})

            context_path = root / "data/news_context/news_context_current.yaml"
            digest_path = root / "data/news/digests/macro_news_digest_2026-05-25.yaml"
            _write_yaml(context_path, {"as_of": "2026-05-24", "active_themes": []})
            _write_yaml(digest_path, {"as_of": "2026-05-25", "items": []})

            with _patch_agent_guidance_paths(guidance_path):
                stance_message = stance_updater.build_user_message(stance_path, fed_path, ecb_path)
                news_message = news_context.build_user_message(context_path, digest_path)

        self.assertIn("## Common agent guidance", stance_message)
        self.assertIn("Credit ETF Prices Are Not Credit Spreads", stance_message)
        self.assertIn("## Common agent guidance", news_message)
        self.assertIn("Credit ETF Prices Are Not Credit Spreads", news_message)

    def test_stance_rss_full_text_is_indented_in_prompt(self):
        formatted = stance_updater._format_rss_items(
            {
                "items": [
                    {
                        "date": "2026-06-05",
                        "type": "speech",
                        "title": "Sample",
                        "full_text": "line one\nline two",
                    }
                ]
            }
        )

        self.assertIn("  full_text: |\n    line one\n    line two", formatted)

    def test_prompt_manifest_warnings_and_save(self):
        metadata = build_prompt_metadata(
            "market",
            "s" * 10_000,
            "u" * (WARNING_CHARS + 1),
            as_of="2026-05-25",
            context={"narratives": {"count": 9, "mode": "essentials"}},
            source_paths=["docs/narratives/test.yaml"],
        )
        self.assertTrue(metadata["warnings"])

        strong = build_prompt_metadata("market", "s", "u" * STRONG_WARNING_CHARS, as_of="2026-05-25")
        self.assertIn("timeout risk", strong["warnings"][0])

        with tempfile.TemporaryDirectory() as tmpdir:
            path = save_prompt_manifest(metadata, output_dir=Path(tmpdir))
            saved = yaml.safe_load(path.read_text())

        self.assertEqual(saved["agent"], "market")
        self.assertEqual(saved["prompt_chars"]["total"], metadata["prompt_chars"]["total"])


def _write_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.dump(data, sort_keys=False))


def _patch_project_root(root: Path):
    from unittest.mock import patch

    return patch.object(market_synthesizer, "PROJECT_ROOT", root)


@contextmanager
def _patch_agent_guidance_paths(path: Path):
    from unittest.mock import patch

    with patch.object(stance_updater, "AGENT_GUIDANCE_PATH", path), patch.object(
        news_context, "AGENT_GUIDANCE_PATH", path
    ):
        yield


if __name__ == "__main__":
    unittest.main()
