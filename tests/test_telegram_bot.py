import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from src.agents.analyst_context import AnalystContextPack
from src.agents.cli_provider import AgentResult

try:
    from src.telegram import bot as telegram_bot
    from src.telegram.bot import (
        TELEGRAM_SAFE_MESSAGE,
        AnalystBot,
        TelegramDraftStreamer,
        TelegramError,
        _chunk_message,
        _format_usage,
        _preview,
        _safe_filename,
    )
    from src.telegram.pty_bridge import (
        STREAM_LIMIT,
        ClaudeBridge,
        CodexBridge,
        _append_event,
        _claude_delta,
        _claude_message_text,
        _codex_completed_text,
        _codex_delta,
    )
except ModuleNotFoundError as exc:
    if exc.name != "telegram":
        raise
    raise unittest.SkipTest("python-telegram-bot is not installed")


class FakeBot:
    def __init__(self, fail_draft=False):
        self.fail_draft = fail_draft
        self.drafts = []

    async def send_message_draft(self, **kwargs):
        if self.fail_draft:
            raise TelegramError("draft unavailable")
        self.drafts.append(kwargs)
        return True


class FakeEditableMessage:
    def __init__(self, text, fail_edit=False):
        self.text = text
        self.edits = []
        self.fail_edit = fail_edit

    async def edit_text(self, text):
        if self.fail_edit:
            raise TelegramError("edit failed")
        self.text = text
        self.edits.append(text)


class FakeChatAction:
    def __init__(self):
        self.actions = []

    async def send_action(self, action):
        self.actions.append(action)


class FakeMessage:
    message_thread_id = None

    def __init__(self, fail_reply_after=None, fail_edit=False):
        self.replies = []
        self.chat = FakeChatAction()
        self.fail_reply_after = fail_reply_after
        self.reply_attempts = 0
        self.fail_edit = fail_edit

    async def reply_text(self, text):
        self.reply_attempts += 1
        if self.fail_reply_after is not None and self.reply_attempts > self.fail_reply_after:
            raise TelegramError("send failed")
        message = FakeEditableMessage(text, fail_edit=self.fail_edit)
        self.replies.append(message)
        return message


class FakeUpdate:
    def __init__(self, bot, fail_reply_after=None, fail_edit=False):
        self._bot = bot
        self.effective_chat = type("Chat", (), {"id": 123})()
        self.effective_user = type("User", (), {"id": 456})()
        self.message = FakeMessage(fail_reply_after=fail_reply_after, fail_edit=fail_edit)

    def get_bot(self):
        return self._bot


class FakeStdout:
    def __init__(self, events):
        self.lines = [json.dumps(event).encode() + b"\n" for event in events]

    async def readline(self):
        if not self.lines:
            return b""
        return self.lines.pop(0)


class FakeProc:
    def __init__(self, events):
        self.stdout = FakeStdout(events)
        self.killed = False

    def kill(self):
        self.killed = True


async def run_to_thread_inline(func, *args, **kwargs):
    return func(*args, **kwargs)


class TelegramBotTests(unittest.TestCase):
    def test_analyst_bot_defaults_to_codex_gpt55(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "state.json"
            with patch.object(telegram_bot, "STATE_FILE", state_path):
                bot = AnalystBot()

        self.assertEqual(bot.provider, "codex")
        self.assertEqual(bot.model, "gpt-5.5")

    def test_codex_first_turn_command_uses_json_and_output_file(self):
        bridge = CodexBridge(model="gpt-test", cwd=Path("/tmp/project"))

        cmd = bridge._command(Path("/tmp/out.txt"))

        self.assertEqual(cmd[:2], ["codex", "exec"])
        self.assertIn("--json", cmd)
        self.assertIn("--output-last-message", cmd)
        self.assertIn("--cd", cmd)
        self.assertIn("gpt-test", cmd)
        self.assertEqual(cmd[-1], "-")

    def test_codex_resume_command_uses_saved_session(self):
        bridge = CodexBridge(session_id="thread-123", cwd=Path("/tmp/project"))

        cmd = bridge._command(Path("/tmp/out.txt"))

        self.assertEqual(cmd[:3], ["codex", "exec", "resume"])
        self.assertIn("--json", cmd)
        self.assertIn("--output-last-message", cmd)
        self.assertIn("thread-123", cmd)
        self.assertIn("gpt-5.5", cmd)

    def test_codex_bridge_defaults_to_gpt55(self):
        bridge = CodexBridge(cwd=Path("/tmp/project"))

        cmd = bridge._command(Path("/tmp/out.txt"))

        self.assertIn("--model", cmd)
        self.assertIn("gpt-5.5", cmd)
        self.assertEqual(cmd[-1], "-")

    def test_claude_command_uses_print_stream_json_and_resume(self):
        bridge = ClaudeBridge(model="sonnet", session_id="sid-123", cwd=Path("/tmp/project"))

        cmd = bridge._command()

        self.assertEqual(cmd[:2], ["claude", "-p"])
        self.assertIn("--output-format", cmd)
        self.assertIn("stream-json", cmd)
        self.assertIn("--verbose", cmd)
        self.assertIn("--include-partial-messages", cmd)
        self.assertIn("--resume", cmd)
        self.assertIn("sid-123", cmd)
        self.assertIn("sonnet", cmd)

    def test_codex_event_text_helpers(self):
        self.assertEqual(_codex_delta({"type": "item.delta", "delta": {"text": "hi"}}), "hi")
        self.assertEqual(_codex_completed_text({"type": "item.completed", "item": {"type": "agent_message", "text": "done"}}), "done")
        self.assertEqual(
            _codex_completed_text({"type": "item.completed", "item": {"type": "command_execution", "text": "ignored"}}),
            "",
        )

    def test_claude_message_text_helper_reads_content_blocks(self):
        event = {"type": "assistant", "message": {"content": [{"type": "text", "text": "hello"}]}}

        self.assertEqual(_claude_message_text(event), "hello")

    def test_claude_delta_helper_reads_nested_stream_text_delta(self):
        event = {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "hello"}}

        self.assertEqual(_claude_delta(event), "hello")

    def test_claude_delta_helper_ignores_thinking_delta(self):
        event = {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "private"}}

        self.assertEqual(_claude_delta(event), "")

    def test_safe_filename_strips_paths(self):
        self.assertEqual(_safe_filename("../secret.txt"), "secret.txt")
        self.assertEqual(_safe_filename("/tmp/report.pdf"), "report.pdf")
        self.assertEqual(_safe_filename(None), "document")

    def test_format_usage_includes_cached_tokens(self):
        usage = {"input_tokens": 100, "output_tokens": 20, "input_tokens_details": {"cached_tokens": 80}}

        self.assertEqual(_format_usage(usage), "in=100, out=20, cached=80")

    def test_chunk_message_stays_below_safe_limit(self):
        chunks = _chunk_message("x" * (TELEGRAM_SAFE_MESSAGE * 2 + 50))

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= TELEGRAM_SAFE_MESSAGE for chunk in chunks))

    def test_preview_keeps_message_start_when_streaming_text_is_long(self):
        text = "start " + ("x" * TELEGRAM_SAFE_MESSAGE) + " Historical FRED/yfinance base"

        preview = _preview(text)

        self.assertTrue(preview.startswith("start "))
        self.assertIn("[streaming continues...]", preview)
        self.assertNotIn("Historical FRED/yfinance base", preview)

    def test_append_event_writes_jsonl(self):
        path = Path("/tmp/telegram-test-events.jsonl")
        path.unlink(missing_ok=True)

        _append_event(path, {"type": "event", "text": "hello"})

        self.assertEqual(path.read_text().strip(), '{"type": "event", "text": "hello"}')
        path.unlink(missing_ok=True)

    def test_stream_limit_handles_large_jsonl_events(self):
        self.assertGreaterEqual(STREAM_LIMIT, 64 * 1024 * 1024)


class ClaudeBridgeStreamingTests(unittest.IsolatedAsyncioTestCase):
    async def test_read_events_streams_nested_content_block_deltas_without_duplicate_final_text(self):
        bridge = ClaudeBridge()
        proc = FakeProc(
            [
                {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "hello"}}},
                {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "ignored"}}},
                {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": " world"}}},
                {"type": "assistant", "message": {"content": [{"type": "text", "text": "hello world"}]}},
                {"type": "result", "session_id": "sid-123", "usage": {"input_tokens": 1}, "result": "hello world"},
            ]
        )
        deltas = []

        async def on_delta(delta):
            deltas.append(delta)

        with patch("src.telegram.pty_bridge._append_event"):
            text = await bridge._read_events(proc, on_delta, timeout=1)

        self.assertEqual(deltas, ["hello", " world"])
        self.assertEqual(text, "hello world")
        self.assertEqual(bridge.session_id, "sid-123")
        self.assertEqual(bridge.last_usage, {"input_tokens": 1})

    async def test_read_events_returns_final_result_when_claude_emits_no_text_delta(self):
        bridge = ClaudeBridge()
        proc = FakeProc(
            [
                {"type": "system", "subtype": "status", "status": "requesting"},
                {"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "ignored"}}},
                {"type": "result", "session_id": "sid-123", "usage": {"output_tokens": 5}, "result": "final only"},
            ]
        )
        deltas = []

        async def on_delta(delta):
            deltas.append(delta)

        with patch("src.telegram.pty_bridge._append_event"):
            text = await bridge._read_events(proc, on_delta, timeout=1)

        self.assertEqual(deltas, [])
        self.assertEqual(text, "final only")
        self.assertEqual(bridge.session_id, "sid-123")
        self.assertEqual(bridge.last_usage, {"output_tokens": 5})


class TelegramDraftStreamerTests(unittest.IsolatedAsyncioTestCase):
    async def test_draft_streamer_edits_visible_message_by_default(self):
        bot = FakeBot()
        streamer = TelegramDraftStreamer(FakeUpdate(bot))

        await streamer.push("hello", force=True)
        await streamer.push("hello world", force=True)

        self.assertEqual(bot.drafts, [])
        self.assertEqual(len(streamer.tg_update.message.replies), 1)
        self.assertEqual(streamer.tg_update.message.replies[0].text, "hello world")

    async def test_draft_streamer_can_send_draft_when_enabled(self):
        bot = FakeBot()
        streamer = TelegramDraftStreamer(FakeUpdate(bot), use_drafts=True)

        await streamer.push("hello", force=True)

        self.assertEqual(bot.drafts[-1]["chat_id"], 123)
        self.assertEqual(bot.drafts[-1]["text"], "hello")

    async def test_draft_streamer_falls_back_to_editable_message(self):
        update = FakeUpdate(FakeBot(fail_draft=True))
        streamer = TelegramDraftStreamer(update)

        await streamer.push("hello", force=True)
        await streamer.push("hello world", force=True)

        self.assertFalse(streamer.enabled)
        self.assertEqual(len(update.message.replies), 1)
        self.assertEqual(update.message.replies[0].text, "hello world")


class FakeBridge:
    def __init__(self, session_id="sid", usage=None, deltas=None, response="response"):
        self.session_id = session_id
        self.last_usage = usage or {}
        self.is_alive = True
        self.stopped = False
        self.deltas = deltas if deltas is not None else ["response"]
        self.response = response

    async def send(self, message, on_delta=None):
        if on_delta:
            for delta in self.deltas:
                await on_delta(delta)
        return self.response

    async def stop(self):
        self.stopped = True
        self.is_alive = False


class TelegramAnalystContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_send_agent_message_streams_visible_edits_and_reuses_final_message(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "state.json"
            state_path.write_text('{"provider": "claude", "model": "model-x", "session_id": "sid"}')
            update = FakeUpdate(FakeBot())
            bridge = FakeBridge(session_id="sid", usage={"input_tokens": 10}, deltas=["partial", " final"], response="partial final")

            with (
                patch.object(telegram_bot, "STATE_FILE", state_path),
                patch.object(telegram_bot, "ALLOWED_USERS", set()),
            ):
                bot = AnalystBot(provider="claude", model="model-x")
                bot.bridge = bridge
                await bot._send_agent_message(update, "question")
                state = telegram_bot._load_state()

        self.assertEqual(update.message.chat.actions, ["typing"])
        self.assertEqual(len(update.message.replies), 1)
        streamed_message = update.message.replies[0]
        self.assertEqual(streamed_message.edits, ["partial final"])
        self.assertEqual(streamed_message.text, "partial final")
        self.assertEqual(state["session_id"], "sid")
        self.assertEqual(state["usage"], {"input_tokens": 10})

    async def test_send_agent_message_does_not_drop_first_chunk_when_final_edit_and_send_fail(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "state.json"
            state_path.write_text('{"provider": "claude", "model": "model-x", "session_id": "sid"}')
            update = FakeUpdate(FakeBot(), fail_reply_after=1, fail_edit=True)
            response = "first chunk\n\n" + ("x" * TELEGRAM_SAFE_MESSAGE)
            bridge = FakeBridge(session_id="sid", deltas=["streaming preview"], response=response)

            sent_chunks = []

            async def fake_reply(_update, text):
                sent_chunks.append(text)
                return len(sent_chunks) > 1

            with (
                patch.object(telegram_bot, "STATE_FILE", state_path),
                patch.object(telegram_bot, "ALLOWED_USERS", set()),
                patch.object(telegram_bot, "_reply_text_safely", side_effect=fake_reply),
            ):
                bot = AnalystBot(provider="claude", model="model-x")
                bot.bridge = bridge
                await bot._send_agent_message(update, "question")

        self.assertEqual(sent_chunks[:2], [_chunk_message(response)[0], _chunk_message(response)[0]])

    async def test_fresh_bridge_seeds_analyst_context_before_creating_bridge(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "state.json"
            context_path = Path(tmpdir) / "analyst_context_2026-05-23.md"
            context_path.write_text("# context")
            pack = AnalystContextPack(
                as_of_date="2026-05-23",
                context_path=context_path,
                source_paths=[Path(tmpdir) / "market_context_2026-05-23.yaml"],
                missing_sources=["news_context"],
            )
            bridge = FakeBridge(session_id="seeded-session")

            with (
                patch.object(telegram_bot, "STATE_FILE", state_path),
                patch.object(telegram_bot, "ALLOWED_USERS", set()),
                patch.object(telegram_bot, "build_context_pack", return_value=pack) as build,
                patch.object(
                    telegram_bot,
                    "seed_analyst_session",
                    return_value=AgentResult("ready", "seeded-session", "claude", 10, 2),
                ) as seed,
                patch.object(telegram_bot, "create_bridge", return_value=bridge) as create,
                patch.object(telegram_bot, "save_session") as save,
                patch.object(telegram_bot.asyncio, "to_thread", side_effect=run_to_thread_inline),
            ):
                bot = AnalystBot(provider="claude", model="model-x")
                result = await bot._ensure_bridge()
                state = telegram_bot._load_state()

        self.assertIs(result, bridge)
        build.assert_called_once_with()
        seed.assert_called_once_with(pack, provider="claude", model="model-x")
        create.assert_called_once_with(provider="claude", model="model-x", session_id="seeded-session")
        save.assert_called_once()
        self.assertEqual(state["session_id"], "seeded-session")
        self.assertEqual(state["as_of_date"], "2026-05-23")
        self.assertIn("context_path", state)
        self.assertEqual(state["missing_sources"], ["news_context"])

    async def test_new_command_seeds_and_sends_initial_review_immediately(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "state.json"
            context_path = Path(tmpdir) / "analyst_context_2026-05-23.md"
            context_path.write_text("# context")
            pack = AnalystContextPack(
                as_of_date="2026-05-23",
                context_path=context_path,
                source_paths=[Path(tmpdir) / "market_context_2026-05-23.yaml"],
                missing_sources=[],
            )
            old_bridge = FakeBridge(session_id="old-session")
            new_bridge = FakeBridge(session_id="new-session")
            update = FakeUpdate(FakeBot())

            with (
                patch.object(telegram_bot, "STATE_FILE", state_path),
                patch.object(telegram_bot, "ALLOWED_USERS", set()),
                patch.object(telegram_bot, "build_context_pack", return_value=pack) as build,
                patch.object(
                    telegram_bot,
                    "seed_analyst_session",
                    return_value=AgentResult("Initial compact review", "new-session", "claude", 10, 2),
                ) as seed,
                patch.object(telegram_bot, "create_bridge", return_value=new_bridge) as create,
                patch.object(telegram_bot, "save_session") as save,
                patch.object(telegram_bot.asyncio, "to_thread", side_effect=run_to_thread_inline),
            ):
                bot = AnalystBot(provider="claude", model="model-x")
                bot.bridge = old_bridge
                await bot.cmd_new(update, None)
                state = telegram_bot._load_state()

        self.assertTrue(old_bridge.stopped)
        build.assert_called_once_with()
        seed.assert_called_once_with(pack, provider="claude", model="model-x")
        create.assert_called_once_with(provider="claude", model="model-x", session_id="new-session")
        save.assert_called_once()
        self.assertIs(bot.bridge, new_bridge)
        self.assertEqual(state["session_id"], "new-session")
        self.assertEqual(state["as_of_date"], "2026-05-23")
        replies = [message.text for message in update.message.replies]
        self.assertEqual(replies[0], "Starting fresh analyst review from the latest pipeline output...")
        self.assertEqual(replies[1], "Initial compact review")

    async def test_saved_session_resumes_without_reseeding(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "state.json"
            state_path.write_text('{"provider": "claude", "model": "model-x", "session_id": "saved-session"}')
            bridge = FakeBridge(session_id="saved-session")

            with (
                patch.object(telegram_bot, "STATE_FILE", state_path),
                patch.object(telegram_bot, "build_context_pack") as build,
                patch.object(telegram_bot, "seed_analyst_session") as seed,
                patch.object(telegram_bot, "create_bridge", return_value=bridge) as create,
            ):
                bot = AnalystBot(provider="claude", model="model-x")
                result = await bot._ensure_bridge()

        self.assertIs(result, bridge)
        build.assert_not_called()
        seed.assert_not_called()
        create.assert_called_once_with(provider="claude", model="model-x", session_id="saved-session")

    async def test_new_replaces_saved_session_with_seeded_session(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "state.json"
            state_path.write_text('{"provider": "claude", "model": "model-x", "session_id": "saved-session"}')
            context_path = Path(tmpdir) / "analyst_context_2026-05-23.md"
            context_path.write_text("# context")
            pack = AnalystContextPack(
                as_of_date="2026-05-23",
                context_path=context_path,
                source_paths=[],
                missing_sources=[],
            )
            update = FakeUpdate(FakeBot())
            new_bridge = FakeBridge(session_id="new-session")

            with (
                patch.object(telegram_bot, "STATE_FILE", state_path),
                patch.object(telegram_bot, "ALLOWED_USERS", set()),
                patch.object(telegram_bot, "create_bridge", return_value=new_bridge),
            ):
                bot = AnalystBot(provider="claude", model="model-x")
                bot.bridge = FakeBridge(session_id="saved-session")
                state = {
                    "provider": "claude",
                    "model": "model-x",
                    "session_id": "new-session",
                    "usage": {"input_tokens": 10, "output_tokens": 2},
                    **telegram_bot._context_metadata(pack),
                    "initial_response": "Initial compact review",
                }

                def fake_seed():
                    telegram_bot._save_state(state)
                    return state

                with (
                    patch.object(bot, "_seed_analyst_context", side_effect=fake_seed),
                    patch.object(telegram_bot.asyncio, "to_thread", side_effect=run_to_thread_inline),
                ):
                    await bot.cmd_new(update, None)
                    state = telegram_bot._load_state()

        self.assertEqual(state["session_id"], "new-session")
        self.assertEqual(state["provider"], "claude")
        self.assertEqual(update.message.replies[-1].text, "Initial compact review")

    async def test_status_reports_context_metadata(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "state.json"
            state_path.write_text(
                '{"provider": "claude", "model": "model-x", "session_id": "sid", '
                '"as_of_date": "2026-05-23", "context_path": "data/analyst_context/ctx.md"}'
            )
            update = FakeUpdate(FakeBot())

            with (
                patch.object(telegram_bot, "STATE_FILE", state_path),
                patch.object(telegram_bot, "ALLOWED_USERS", set()),
            ):
                bot = AnalystBot(provider="claude", model="model-x")
                await bot.cmd_status(update, None)

        text = update.message.replies[-1].text
        self.assertIn("As of: 2026-05-23", text)
        self.assertIn("Context: data/analyst_context/ctx.md", text)


if __name__ == "__main__":
    unittest.main()
