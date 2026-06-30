import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src.agents import analyst_session, market_synthesizer
from src.agents.cli_provider import AgentResult


class AnalystSessionTests(unittest.TestCase):
    def test_market_synthesizer_prompt_mentions_interactive_consumer_without_schema_change(self):
        prompt = market_synthesizer.SYSTEM_PROMPT

        self.assertIn("interactive analyst", prompt)
        self.assertIn("Keep the schema unchanged", prompt)
        self.assertIn("sector rationales should explain transmission mechanisms", prompt)
        self.assertIn("YAML schema:", prompt)

    def test_launch_seeds_saves_and_resumes_analyst_session(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            context_path = Path(tmpdir) / "analyst_context_2026-05-23.md"
            context_path.write_text("# context")
            pack = analyst_session.AnalystContextPack(
                as_of_date="2026-05-23",
                context_path=context_path,
                source_paths=[Path(tmpdir) / "market_context_2026-05-23.yaml"],
                missing_sources=["news_context"],
            )
            result = AgentResult(text="ready", session_id="session-123", provider="claude")

            with (
                patch("src.agents.analyst_session.build_context_pack", return_value=pack),
                patch("src.agents.analyst_session.seed_analyst_session", return_value=result) as seed,
                patch("src.agents.analyst_session.save_session") as save,
                patch("src.agents.analyst_session.resume_provider") as resume,
            ):
                exit_code = analyst_session.launch_analyst(as_of="2026-05-23", provider="claude", model="model-x")

        self.assertEqual(exit_code, 0)
        seed.assert_called_once_with(pack, provider="claude", model="model-x")
        save.assert_called_once()
        args, kwargs = save.call_args
        self.assertEqual(args[:4], ("analyst", "session-123", "claude", "model-x"))
        self.assertEqual(kwargs["metadata"]["as_of_date"], "2026-05-23")
        self.assertIn("context_path", kwargs["metadata"])
        self.assertEqual(kwargs["metadata"]["missing_sources"], ["news_context"])
        resume.assert_called_once_with("claude", "session-123")

    def test_seed_prompt_uses_context_pack_and_avoids_yaml_generation(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            context_path = Path(tmpdir) / "analyst_context_2026-05-23.md"
            context_path.write_text("market context body " * 2000)
            pack = analyst_session.AnalystContextPack(
                as_of_date="2026-05-23",
                context_path=context_path,
                source_paths=[],
                missing_sources=[],
            )

            with patch("src.agents.analyst_session.call_agent_cli", return_value=AgentResult("ready", "sid", "codex")) as call:
                analyst_session.seed_analyst_session(pack, provider="codex", model=None)

        args, kwargs = call.call_args
        self.assertIn("interactive macro and credit market analyst", args[0])
        self.assertIn("Telegram", args[0])
        self.assertIn("avoid markdown", args[0])
        self.assertIn("dig further into the final pipeline output", args[0])
        self.assertIn("market context body", args[1])
        self.assertIn("Produce an initial compact review", args[1])
        self.assertIn("regime readout", args[1])
        self.assertIn("Do not generate a new market_context YAML", args[1])
        self.assertEqual(kwargs["provider"], "codex")
        self.assertEqual(kwargs["timeout"], 300)


if __name__ == "__main__":
    unittest.main()
