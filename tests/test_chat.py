import unittest
from unittest.mock import patch

from src.agents import chat


class ChatCliTests(unittest.TestCase):
    def test_analyst_without_provider_defaults_to_codex(self):
        argv = ["chat.py", "analyst", "--as-of", "2026-05-23"]
        with patch("sys.argv", argv), patch("src.agents.chat.launch_analyst", return_value=0) as launch:
            exit_code = chat.main()

        self.assertEqual(exit_code, 0)
        launch.assert_called_once_with(as_of="2026-05-23", provider="codex", model=None)

    def test_analyst_without_resume_spawns_fresh_session(self):
        argv = ["chat.py", "analyst", "--as-of", "2026-05-23", "--agent-provider", "codex", "--model", "gpt-x"]
        with patch("sys.argv", argv), patch("src.agents.chat.launch_analyst", return_value=0) as launch:
            exit_code = chat.main()

        self.assertEqual(exit_code, 0)
        launch.assert_called_once_with(as_of="2026-05-23", provider="codex", model="gpt-x")

    def test_analyst_resume_uses_saved_session(self):
        session = {
            "agent": "analyst",
            "session_id": "sid",
            "provider": "claude",
            "model": "model-x",
            "date": "2026-05-25",
        }
        argv = ["chat.py", "analyst", "--resume"]
        with (
            patch("sys.argv", argv),
            patch("src.agents.chat.get_latest_session", return_value=session) as latest,
            patch("src.agents.chat._resume_claude") as resume,
        ):
            exit_code = chat.main()

        self.assertEqual(exit_code, 0)
        latest.assert_called_once_with(agent="analyst", provider=None)
        resume.assert_called_once_with("sid")


if __name__ == "__main__":
    unittest.main()
