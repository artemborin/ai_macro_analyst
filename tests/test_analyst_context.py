import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from src.agents import analyst_context


class AnalystContextTests(unittest.TestCase):
    def test_build_context_pack_uses_latest_market_context_and_optional_sources(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            _write_yaml(root / "data/output/market_context_2026-05-22.yaml", {"as_of_date": "2026-05-22"})
            _write_yaml(root / "data/output/market_context_2026-05-23.yaml", {"as_of_date": "2026-05-23"})
            _write_yaml(root / "data/stats/stats_2026-05-22.yaml", {"as_of": "2026-05-22"})
            _write_yaml(root / "data/stance/stance_current.yaml", {"fed": {"bias": "hold"}})
            _write_yaml(root / "docs/narratives/soft_landing.yaml", {"id": "soft_landing"})
            _write_yaml(root / "docs/concepts/market_regime.yaml", {"id": "market_regime"})
            (root / "docs/agent_guidance").mkdir(parents=True)
            (root / "docs/agent_guidance/common_mistakes.md").write_text(
                "# Common Agent Mistakes\n\n## Credit ETF Prices Are Not Credit Spreads\n"
            )
            _write_yaml(root / "docs/reference/catalog.yaml", {"items": []})
            _write_yaml(root / "docs/reference/frameworks/macro_credit_transmission.yaml", {"id": "macro_credit"})

            with patch_module_paths(root):
                pack = analyst_context.build_context_pack(output_dir=root / "data/analyst_context")

            text = pack.context_path.read_text()
            self.assertEqual(pack.as_of_date, "2026-05-23")
            self.assertIn("market_context_2026-05-23.yaml", text)
            self.assertIn("stats_2026-05-22.yaml", text)
            self.assertIn("common_agent_guidance: docs/agent_guidance/common_mistakes.md", text)
            self.assertIn("Credit ETF Prices Are Not Credit Spreads", text)
            self.assertIn("soft_landing.yaml", text)
            self.assertNotIn("macro_credit_transmission.yaml", text)
            self.assertIn("news_context: MISSING", text)
            self.assertIn("news_digest: MISSING", text)
            self.assertIn("news_context", pack.missing_sources)

    def test_as_of_requires_exact_market_context(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            _write_yaml(root / "data/output/market_context_2026-05-23.yaml", {"as_of_date": "2026-05-23"})

            with patch_module_paths(root):
                with self.assertRaisesRegex(analyst_context.AnalystContextError, "No market context found"):
                    analyst_context.build_context_pack(as_of="2026-05-22", output_dir=root / "data/analyst_context")


def _write_yaml(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.dump(data, sort_keys=False))


def patch_module_paths(root: Path):
    return patch.multiple(
        analyst_context,
        PROJECT_ROOT=root,
        DATA_DIR=root / "data",
        OUTPUT_DIR=root / "data/output",
        STATS_DIR=root / "data/stats",
        STANCE_DIR=root / "data/stance",
        NEWS_CONTEXT_DIR=root / "data/news_context",
        NEWS_DIGEST_DIR=root / "data/news/digests",
        ANALYST_CONTEXT_DIR=root / "data/analyst_context",
        NARRATIVES_DIR=root / "docs/narratives",
        CONCEPTS_DIR=root / "docs/concepts",
        AGENT_GUIDANCE_PATH=root / "docs/agent_guidance/common_mistakes.md",
        REFERENCE_DIR=root / "docs/reference",
    )


if __name__ == "__main__":
    unittest.main()
