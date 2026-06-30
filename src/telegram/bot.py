"""Telegram bot: thin tunnel between Telegram and an interactive agent."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
import tempfile
import time
import random
import traceback
from pathlib import Path

from dotenv import load_dotenv

_SRC_ROOT = Path(__file__).resolve().parents[1]
_removed_src_paths = [p for p in sys.path if Path(p or ".").resolve() == _SRC_ROOT]
for _path in _removed_src_paths:
    sys.path.remove(_path)
if "telegram" in sys.modules and str(getattr(sys.modules["telegram"], "__file__", "")).startswith(str(_SRC_ROOT)):
    del sys.modules["telegram"]
from telegram import Update
from telegram.error import TelegramError
from telegram.ext import Application, CommandHandler, MessageHandler, filters
sys.path.extend(_removed_src_paths)

try:
    from .pty_bridge import CLAUDE_EVENT_LOG, CODEX_EVENT_LOG, ERROR_LOG, TMUX_SESSION, AgentProvider, append_error, create_bridge
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from pty_bridge import CLAUDE_EVENT_LOG, CODEX_EVENT_LOG, ERROR_LOG, TMUX_SESSION, AgentProvider, append_error, create_bridge

PROJECT_ROOT = Path(__file__).resolve().parents[2]

try:
    from src.agents.analyst_context import AnalystContextError, AnalystContextPack, build_context_pack
    from src.agents.analyst_session import seed_analyst_session
    from src.agents.cli_provider import AgentCliError, resolve_model
    from src.agents.sessions import save_session
except ImportError:
    sys.path.insert(0, str(PROJECT_ROOT / "src"))
    from agents.analyst_context import AnalystContextError, AnalystContextPack, build_context_pack
    from agents.analyst_session import seed_analyst_session
    from agents.cli_provider import AgentCliError, resolve_model
    from agents.sessions import save_session

load_dotenv(PROJECT_ROOT / ".env")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
ALLOWED_USERS = {int(uid.strip()) for uid in os.environ.get("TELEGRAM_ALLOWED_USERS", "").split(",") if uid.strip()}

TELEGRAM_MAX_MESSAGE = 4096
TELEGRAM_SAFE_MESSAGE = 3500
TELEGRAM_STREAM_EDIT_INTERVAL = 3.0
TELEGRAM_STREAM_EDIT_MIN_CHARS = 256
STATE_FILE = PROJECT_ROOT / "data" / "sessions" / "telegram_bot_state.json"


def _load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except json.JSONDecodeError:
            log.warning("Ignoring invalid Telegram bot state file")
    return {}


def _save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))


class AnalystBot:
    def __init__(self, provider: AgentProvider = "codex", model: str | None = None):
        state = _load_state()
        self.provider = state.get("provider", provider)
        self.model = state.get("model") or model or resolve_model(self.provider)
        self.bridge = None
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._processing = False

    async def _ensure_bridge(self):
        if self.bridge is None or not self.bridge.is_alive:
            state = _load_state()
            session_id = state.get("session_id")
            if not session_id:
                state = await asyncio.to_thread(self._seed_analyst_context)
                session_id = state["session_id"]
            self.bridge = create_bridge(
                provider=self.provider,
                model=self.model,
                session_id=session_id,
            )
        return self.bridge

    def _seed_analyst_context(self) -> dict:
        try:
            context_pack = build_context_pack()
            resolved_model = resolve_model(self.provider, self.model)
            result = seed_analyst_session(context_pack, provider=self.provider, model=resolved_model)
        except (AnalystContextError, AgentCliError, OSError) as e:
            raise RuntimeError(f"failed to seed analyst context: {e}") from e

        if not result.session_id:
            raise RuntimeError("failed to seed analyst context: provider did not return a session ID")

        metadata = _context_metadata(context_pack)
        state = {
            "provider": self.provider,
            "model": resolved_model,
            "session_id": result.session_id,
            "usage": {
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
            },
            **metadata,
        }

        _save_state(state)
        save_session("analyst", result.session_id, self.provider, resolved_model, metadata=metadata)
        self.model = resolved_model
        return {**state, "initial_response": result.text}

    async def handle_message(self, update: Update, context) -> None:
        if not self._is_allowed(update):
            return

        text = update.message.text
        if not text:
            return

        # Queue messages and process them batched
        self._queue.put_nowait(text)

        if self._processing:
            await update.message.reply_text("[queued, will send after current response]")
            return

        self._processing = True
        try:
            while not self._queue.empty():
                # Drain queue: batch messages sent in quick succession
                await asyncio.sleep(0.5)
                messages = []
                while not self._queue.empty():
                    messages.append(self._queue.get_nowait())

                combined = "\n".join(messages)
                await self._send_agent_message(update, combined)
        finally:
            self._processing = False

    async def handle_photo(self, update: Update, context) -> None:
        """Forward photos to the agent with optional caption."""
        if not self._is_allowed(update):
            return

        photo = update.message.photo[-1]
        file = await context.bot.get_file(photo.file_id)

        tmp_dir = Path(tempfile.mkdtemp(prefix="tg-photo-"))
        file_path = tmp_dir / f"{photo.file_id}.jpg"
        await file.download_to_drive(str(file_path))

        caption = update.message.caption or "Analyze this image."
        message = f"[Image saved to: {file_path}]\n{caption}"
        await self._send_agent_message(update, message)

    async def handle_document(self, update: Update, context) -> None:
        """Forward documents to the agent."""
        if not self._is_allowed(update):
            return

        doc = update.message.document
        file = await context.bot.get_file(doc.file_id)

        tmp_dir = Path(tempfile.mkdtemp(prefix="tg-doc-"))
        safe_name = _safe_filename(doc.file_name)
        file_path = tmp_dir / safe_name
        await file.download_to_drive(str(file_path))

        caption = update.message.caption or f"I'm sending you a file: {safe_name}"
        message = f"[Document saved to: {file_path}]\n{caption}"
        await self._send_agent_message(update, message)

    async def cmd_start(self, update: Update, context) -> None:
        if not self._is_allowed(update):
            return
        await update.message.reply_text(
            f"Macro analyst bot ready.\n"
            f"Provider: {self.provider}\n"
            f"Commands:\n"
            f"  /new — fresh latest-output review\n"
            f"  /stop — stop active agent process\n"
            f"  /provider — switch claude/codex\n"
            f"  /run — data-only pipeline; /run full runs agents too\n"
            f"  /attach — show local event log watch command\n"
            f"  /status — current state"
        )

    async def cmd_new(self, update: Update, context) -> None:
        if not self._is_allowed(update):
            return
        if self.bridge:
            await self.bridge.stop()
            self.bridge = None
        _save_state({"provider": self.provider, "model": self.model})
        await update.message.reply_text("Starting fresh analyst review from the latest pipeline output...")
        try:
            state = await asyncio.to_thread(self._seed_analyst_context)
            self.bridge = create_bridge(
                provider=self.provider,
                model=self.model,
                session_id=state["session_id"],
            )
        except RuntimeError as e:
            await update.message.reply_text(f"Could not start fresh analyst review: {e}")
            return

        initial_response = state.get("initial_response") or "Fresh analyst session started."
        for chunk in _chunk_message(initial_response):
            await _reply_text_safely(update, chunk)

    async def cmd_stop(self, update: Update, context) -> None:
        """Kill the agent process to interrupt it."""
        if not self._is_allowed(update):
            return
        if self.bridge and self.bridge.is_alive:
            await self.bridge.stop()
            self.bridge = None
            await update.message.reply_text("Agent stopped. Next message resumes the saved session.")
        else:
            await update.message.reply_text("No active session.")

    async def cmd_provider(self, update: Update, context) -> None:
        if not self._is_allowed(update):
            return
        args = context.args
        if not args or args[0] not in ("claude", "codex"):
            await update.message.reply_text(f"Current: {self.provider}\nUsage: /provider claude|codex")
            return
        new_provider = args[0]
        if new_provider != self.provider:
            if self.bridge:
                await self.bridge.stop()
                self.bridge = None
            self.provider = new_provider
            self.model = resolve_model(new_provider)
            _save_state({"provider": new_provider, "model": self.model})
        await update.message.reply_text(f"Provider set to: {self.provider}")

    async def cmd_run(self, update: Update, context) -> None:
        if not self._is_allowed(update):
            return
        full = bool(context.args and context.args[0] == "full")
        await update.message.reply_text("Running daily pipeline..." if full else "Running daily data pipeline...")
        cmd = [
            "conda", "run", "-n", "macro-analyst", "python",
            str(PROJECT_ROOT / "src" / "data" / "run_daily.py"),
        ]
        if not full:
            cmd.append("--data-only")
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=str(PROJECT_ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
            )
            stdout, _ = await proc.communicate()
            status = "completed" if proc.returncode == 0 else f"failed (exit {proc.returncode})"
            output = stdout.decode()[-3000:] if stdout else ""
            await update.message.reply_text(f"Pipeline {status}.\n{output}".strip()[:TELEGRAM_MAX_MESSAGE])
        except Exception as e:
            await update.message.reply_text(f"Pipeline error: {e}")

        if self.bridge:
            await self.bridge.stop()
            self.bridge = None
        self._save_current_state(clear_session=True)
        await update.message.reply_text("Agent session reset. Next message starts fresh.")

    async def cmd_attach(self, update: Update, context) -> None:
        """Show how to watch the shared Codex event log locally."""
        if not self._is_allowed(update):
            return
        await update.message.reply_text(
            f"Watch JSONL events locally:\n\n"
            f"  tail -f {CODEX_EVENT_LOG}\n"
            f"  tail -f {CLAUDE_EVENT_LOG}\n\n"
            f"Or in tmux:\n\n"
            f"  tmux new-session -A -s {TMUX_SESSION} 'tail -f {CODEX_EVENT_LOG} {CLAUDE_EVENT_LOG}'"
        )

    async def cmd_status(self, update: Update, context) -> None:
        if not self._is_allowed(update):
            return
        alive = self.bridge is not None and self.bridge.is_alive
        state = _load_state()
        await update.message.reply_text(
            f"Provider: {self.provider}\n"
            f"Model: {self.model or 'default'}\n"
            f"Agent alive: {alive}\n"
            f"Session: {state.get('session_id', 'none')}\n"
            f"As of: {state.get('as_of_date', 'none')}\n"
            f"Context: {state.get('context_path', 'none')}\n"
            f"Usage: {_format_usage(state.get('usage', {}))}\n"
            f"Codex log: {CODEX_EVENT_LOG}\n"
            f"Claude log: {CLAUDE_EVENT_LOG}\n"
            f"Error log: {ERROR_LOG}"
        )

    async def _send_agent_message(self, update: Update, message: str) -> None:
        await update.message.chat.send_action("typing")
        streamer = TelegramDraftStreamer(update)
        buffer: list[str] = []

        async def on_delta(delta: str) -> None:
            buffer.append(delta)
            await streamer.push("".join(buffer))

        bridge = await self._ensure_bridge()
        try:
            response = await bridge.send(message, on_delta=on_delta)
            self._save_current_state()
        except Exception as e:
            log.exception("Bridge error")
            append_error(
                f"{time.strftime('%Y-%m-%d %H:%M:%S')} provider={self.provider} "
                f"error={type(e).__name__}: {e}\n{traceback.format_exc()}"
            )
            response = f"[bridge error: {e}]"

        response = response or "".join(buffer).strip() or "[no response from agent]"
        await streamer.finish()
        chunks = _chunk_message(response)
        if streamer.fallback_message is not None:
            first_delivered = await _safe_edit(streamer.fallback_message, chunks[0])
            if not first_delivered:
                first_delivered = await _reply_text_safely(update, chunks[0])
            if first_delivered:
                chunks = chunks[1:]
        for chunk in chunks:
            await _reply_text_safely(update, chunk)

    def _save_current_state(self, clear_session: bool = False) -> None:
        session_id = None if clear_session or not self.bridge else self.bridge.session_id
        usage = {} if clear_session or not self.bridge else getattr(self.bridge, "last_usage", {})
        previous = _load_state()
        state = {"provider": self.provider, "model": self.model, "usage": usage}
        if session_id:
            state["session_id"] = session_id
            for key in ("as_of_date", "context_path", "source_paths", "missing_sources"):
                if key in previous:
                    state[key] = previous[key]
        _save_state(state)

    def _is_allowed(self, update: Update) -> bool:
        user_id = update.effective_user.id
        if ALLOWED_USERS and user_id not in ALLOWED_USERS:
            log.warning(f"Rejected message from user {user_id}")
            return False
        return True


def _chunk_message(text: str) -> list[str]:
    if len(text) <= TELEGRAM_SAFE_MESSAGE:
        return [text]
    chunks = []
    while text:
        if len(text) <= TELEGRAM_SAFE_MESSAGE:
            chunks.append(text)
            break
        split_at = text.rfind("\n", 0, TELEGRAM_SAFE_MESSAGE)
        if split_at == -1:
            split_at = text.rfind(" ", 0, TELEGRAM_SAFE_MESSAGE)
        if split_at == -1:
            split_at = TELEGRAM_SAFE_MESSAGE
        chunks.append(text[:split_at])
        text = text[split_at:].lstrip()
    return chunks


def _preview(text: str) -> str:
    if not text:
        return "..."
    if len(text) <= TELEGRAM_SAFE_MESSAGE:
        return text
    return text[: TELEGRAM_SAFE_MESSAGE - 64].rstrip() + "\n\n[streaming continues...]"


class TelegramDraftStreamer:
    def __init__(self, update: Update, use_drafts: bool = False):
        self.tg_update = update
        self.draft_id = random.randint(1, 2_147_483_647)
        self.enabled = use_drafts
        self.last_text = ""
        self.last_sent = 0.0
        self.fallback_message = None

    async def push(self, text: str, force: bool = False) -> None:
        text = _preview(text)
        if not text or text == self.last_text:
            return
        now = time.monotonic()
        if (
            not force
            and now - self.last_sent < TELEGRAM_STREAM_EDIT_INTERVAL
            and len(text) - len(self.last_text) < TELEGRAM_STREAM_EDIT_MIN_CHARS
        ):
            return
        self.last_text = text
        self.last_sent = now

        if self.enabled:
            try:
                await self.tg_update.get_bot().send_message_draft(
                    chat_id=self.tg_update.effective_chat.id,
                    draft_id=self.draft_id,
                    text=text,
                    message_thread_id=getattr(self.tg_update.message, "message_thread_id", None),
                )
                return
            except TelegramError:
                self.enabled = False

        if self.fallback_message is None:
            self.fallback_message = await self.tg_update.message.reply_text(text)
        else:
            await _safe_edit(self.fallback_message, text)

    async def finish(self) -> None:
        if self.enabled and self.last_text:
            try:
                await self.tg_update.get_bot().send_message_draft(
                    chat_id=self.tg_update.effective_chat.id,
                    draft_id=self.draft_id,
                    text="",
                    message_thread_id=getattr(self.tg_update.message, "message_thread_id", None),
                )
            except TelegramError:
                pass


def _safe_filename(name: str | None) -> str:
    return Path(name or "document").name or "document"


async def _safe_edit(message, text: str) -> bool:
    try:
        await message.edit_text(text[:TELEGRAM_SAFE_MESSAGE])
        return True
    except TelegramError as e:
        append_error(f"{time.strftime('%Y-%m-%d %H:%M:%S')} telegram_edit_error={type(e).__name__}: {e}")
        return False


async def _reply_text_safely(update: Update, text: str) -> bool:
    try:
        await update.message.reply_text(text)
        return True
    except TelegramError as e:
        append_error(f"{time.strftime('%Y-%m-%d %H:%M:%S')} telegram_send_error={type(e).__name__}: {e}")

    if len(text) <= 800:
        return False

    midpoint = len(text) // 2
    split_at = text.rfind("\n", 0, midpoint)
    if split_at == -1:
        split_at = text.rfind(" ", 0, midpoint)
    if split_at == -1:
        split_at = midpoint
    left_ok = await _reply_text_safely(update, text[:split_at].rstrip())
    right_ok = await _reply_text_safely(update, text[split_at:].lstrip())
    return left_ok and right_ok


def _format_usage(usage: dict) -> str:
    if not usage:
        return "none"
    cached = (
        usage.get("cached_tokens")
        or usage.get("input_tokens_details", {}).get("cached_tokens")
        or usage.get("prompt_tokens_details", {}).get("cached_tokens")
    )
    parts = [
        f"in={usage.get('input_tokens', usage.get('prompt_tokens', '?'))}",
        f"out={usage.get('output_tokens', usage.get('completion_tokens', '?'))}",
    ]
    if cached is not None:
        parts.append(f"cached={cached}")
    return ", ".join(parts)


def _context_metadata(context_pack: AnalystContextPack) -> dict:
    metadata = {
        "as_of_date": context_pack.as_of_date,
        "context_path": _relative_path(context_pack.context_path),
        "source_paths": [_relative_path(path) for path in context_pack.source_paths],
    }
    if context_pack.missing_sources:
        metadata["missing_sources"] = context_pack.missing_sources
    return metadata


def _relative_path(path: Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def main():
    if not TELEGRAM_BOT_TOKEN:
        print("TELEGRAM_BOT_TOKEN not set in .env", file=sys.stderr)
        sys.exit(1)
    if not ALLOWED_USERS:
        print("TELEGRAM_ALLOWED_USERS not set in .env", file=sys.stderr)
        sys.exit(1)

    provider: AgentProvider = os.environ.get("ANALYST_PROVIDER", "codex")
    model = os.environ.get("ANALYST_MODEL")

    bot = AnalystBot(provider=provider, model=model)

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", bot.cmd_start))
    app.add_handler(CommandHandler("new", bot.cmd_new))
    app.add_handler(CommandHandler("stop", bot.cmd_stop))
    app.add_handler(CommandHandler("provider", bot.cmd_provider))
    app.add_handler(CommandHandler("run", bot.cmd_run))
    app.add_handler(CommandHandler("attach", bot.cmd_attach))
    app.add_handler(CommandHandler("status", bot.cmd_status))
    app.add_handler(MessageHandler(filters.PHOTO, bot.handle_photo))
    app.add_handler(MessageHandler(filters.Document.ALL, bot.handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, bot.handle_message))

    log.info(f"Starting bot (provider={provider}, model={model or 'default'})")
    app.run_polling()


if __name__ == "__main__":
    main()
