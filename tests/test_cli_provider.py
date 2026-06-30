import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from src.agents.cli_provider import AgentCliError, AgentResult, call_agent_cli, resolve_model


class CliProviderTests(unittest.TestCase):
    def test_resolve_model_defaults_by_provider(self):
        self.assertEqual(resolve_model("claude"), "claude-sonnet-4-6")
        self.assertEqual(resolve_model("codex"), "gpt-5.5")
        self.assertEqual(resolve_model("codex", "gpt-5.1"), "gpt-5.1")

    def test_claude_command_uses_json_output_and_session_id(self):
        calls = []
        json_response = json.dumps({
            "result": "as_of: 2026-05-23\n",
            "session_id": "test-session-uuid",
            "usage": {"input_tokens": 100, "output_tokens": 50},
        })

        def fake_run(cmd, **kwargs):
            calls.append((cmd, kwargs))
            return subprocess.CompletedProcess(cmd, 0, stdout=json_response, stderr="")

        with patch("src.agents.cli_provider.subprocess.run", side_effect=fake_run):
            result = call_agent_cli("system", "user", "claude-sonnet-4-6", provider="claude")

        cmd, kwargs = calls[0]
        self.assertIsInstance(result, AgentResult)
        self.assertEqual(result.text, "as_of: 2026-05-23")
        self.assertEqual(result.session_id, "test-session-uuid")
        self.assertEqual(result.provider, "claude")
        self.assertEqual(result.input_tokens, 100)
        self.assertEqual(result.output_tokens, 50)
        self.assertEqual(cmd[:4], ["claude", "-p", "--model", "claude-sonnet-4-6"])
        self.assertIn("--system-prompt-file", cmd)
        self.assertIn("--output-format", cmd)
        self.assertIn("json", cmd)
        self.assertIn("--session-id", cmd)
        self.assertNotIn("--no-session-persistence", cmd)
        self.assertEqual(kwargs["input"], "user")
        self.assertEqual(kwargs["timeout"], 300)

    def test_codex_command_returns_agent_result(self):
        calls = []
        jsonl_output = "\n".join([
            json.dumps({"type": "thread.started", "thread_id": "codex-session-uuid"}),
            json.dumps({"type": "item.completed", "item": {"text": "ignored"}}),
            json.dumps({"type": "turn.completed", "usage": {"input_tokens": 200, "output_tokens": 80}}),
        ])

        def fake_run(cmd, **kwargs):
            calls.append((cmd, kwargs))
            output_path = Path(cmd[cmd.index("--output-last-message") + 1])
            output_path.write_text("as_of: 2026-05-23\n")
            return subprocess.CompletedProcess(cmd, 0, stdout=jsonl_output, stderr="")

        with patch("src.agents.cli_provider.subprocess.run", side_effect=fake_run):
            result = call_agent_cli("system", "user", None, provider="codex", timeout=600)

        cmd, kwargs = calls[0]
        self.assertIsInstance(result, AgentResult)
        self.assertEqual(result.text, "as_of: 2026-05-23")
        self.assertEqual(result.session_id, "codex-session-uuid")
        self.assertEqual(result.provider, "codex")
        self.assertEqual(result.input_tokens, 200)
        self.assertEqual(result.output_tokens, 80)
        self.assertEqual(cmd[:4], ["codex", "exec", "--model", "gpt-5.5"])
        self.assertIn("--sandbox", cmd)
        self.assertIn("read-only", cmd)
        self.assertIn("--json", cmd)
        self.assertNotIn("--ephemeral", cmd)
        self.assertIn("## System instructions", kwargs["input"])
        self.assertIn("## User input", kwargs["input"])
        self.assertEqual(kwargs["timeout"], 600)

    def test_codex_failure_includes_stdout_when_stderr_is_empty(self):
        jsonl_output = "Error: failed to initialize in-process app-server client"

        def fake_run(cmd, **kwargs):
            return subprocess.CompletedProcess(cmd, 1, stdout=jsonl_output, stderr="")

        with patch("src.agents.cli_provider.subprocess.run", side_effect=fake_run):
            with self.assertRaisesRegex(AgentCliError, "stdout:"):
                call_agent_cli("system", "user", None, provider="codex")


if __name__ == "__main__":
    unittest.main()
