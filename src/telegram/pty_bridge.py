"""Turn-based agent bridges for Telegram."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Awaitable, Callable, Literal

AgentProvider = Literal["claude", "codex"]
DeltaCallback = Callable[[str], Awaitable[None]]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = PROJECT_ROOT / "src"
for import_root in (PROJECT_ROOT, SRC_ROOT):
    import_root_str = str(import_root)
    if import_root_str not in sys.path:
        sys.path.insert(0, import_root_str)

try:
    from src.agents.cli_provider import resolve_model
except ModuleNotFoundError:
    from agents.cli_provider import resolve_model

CODEX_EVENT_LOG = PROJECT_ROOT / "data" / "sessions" / "telegram_codex_events.jsonl"
CLAUDE_EVENT_LOG = PROJECT_ROOT / "data" / "sessions" / "telegram_claude_events.jsonl"
EVENT_LOG = CODEX_EVENT_LOG
ERROR_LOG = PROJECT_ROOT / "data" / "sessions" / "telegram_bot_errors.log"
TMUX_SESSION = "analyst-tg-watch"
STREAM_LIMIT = 64 * 1024 * 1024


def _append_event(path: Path, event: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def append_error(message: str) -> None:
    ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
    with ERROR_LOG.open("a") as f:
        f.write(message.rstrip() + "\n")


class ClaudeBridge:
    """Claude JSONL bridge: one `claude -p` process per Telegram turn."""

    def __init__(self, model: str | None = None, session_id: str | None = None, cwd: Path | None = None):
        self.model = model
        self.session_id = session_id
        self.cwd = cwd or PROJECT_ROOT
        self.last_usage: dict = {}
        self._proc: asyncio.subprocess.Process | None = None
        self._lock = asyncio.Lock()

    @property
    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    async def send(self, message: str, on_delta: DeltaCallback | None = None, timeout: float = 120.0) -> str:
        async with self._lock:
            proc = await asyncio.create_subprocess_exec(
                *self._command(),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                cwd=str(self.cwd),
                env={**os.environ, "NO_COLOR": "1"},
                limit=STREAM_LIMIT,
            )
            self._proc = proc
            assert proc.stdin
            proc.stdin.write(message.encode())
            await proc.stdin.drain()
            proc.stdin.close()
            await proc.stdin.wait_closed()
            try:
                text = await self._read_events(proc, on_delta, timeout)
                if await proc.wait() != 0:
                    err = (await proc.stderr.read()).decode(errors="replace").strip() if proc.stderr else ""
                    raise RuntimeError(err or "claude CLI failed")
                if not text and proc.stderr:
                    err = (await proc.stderr.read()).decode(errors="replace").strip()
                    if err:
                        raise RuntimeError(err)
                return text
            finally:
                self._proc = None

    async def _read_events(
        self,
        proc: asyncio.subprocess.Process,
        on_delta: DeltaCallback | None,
        timeout: float,
    ) -> str:
        parts: list[str] = []
        fallback = ""
        snapshot = ""
        deadline = asyncio.get_event_loop().time() + timeout

        while True:
            remaining = deadline - asyncio.get_event_loop().time()
            if remaining <= 0:
                proc.kill()
                raise TimeoutError("claude CLI timed out")

            assert proc.stdout
            try:
                line = await asyncio.wait_for(proc.stdout.readline(), timeout=remaining)
            except asyncio.TimeoutError:
                proc.kill()
                raise TimeoutError("claude CLI timed out")
            if not line:
                break

            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            _append_event(CLAUDE_EVENT_LOG, event)

            etype = event.get("type")
            if etype == "result":
                self.session_id = event.get("session_id", self.session_id)
                self.last_usage = event.get("usage", {})
                fallback = event.get("result", "") or fallback

            stream_event = event.get("event") if etype == "stream_event" and isinstance(event.get("event"), dict) else event
            stream_type = stream_event.get("type")

            if stream_type == "content_block_delta":
                text = _claude_delta(stream_event)
                if text:
                    parts.append(text)
                    if on_delta:
                        await on_delta(text)
            elif stream_type == "assistant_message":
                text = stream_event.get("content", "")
                if text:
                    parts.append(text)
                    if on_delta:
                        await on_delta(text)
            else:
                text = _claude_message_text(event)
                if text:
                    if parts:
                        snapshot = text
                        continue
                    if text.startswith(snapshot):
                        delta = text[len(snapshot):]
                        snapshot = text
                    elif text != snapshot:
                        delta = text if not snapshot else ""
                        snapshot = text
                    else:
                        delta = ""
                    if delta:
                        parts.append(delta)
                        if on_delta:
                            await on_delta(delta)

        return "".join(parts).strip() or snapshot.strip() or fallback.strip()

    def _command(self) -> list[str]:
        cmd = [
            "claude",
            "-p",
            "--output-format",
            "stream-json",
            "--verbose",
            "--include-partial-messages",
            "--permission-mode",
            "bypassPermissions",
        ]
        if self.session_id:
            cmd += ["--resume", self.session_id]
        if self.model:
            cmd += ["--model", self.model]
        return cmd

    async def stop(self) -> None:
        if self._proc and self._proc.returncode is None:
            self._proc.stdin.close()
            try:
                await asyncio.wait_for(self._proc.wait(), timeout=5.0)
            except asyncio.TimeoutError:
                self._proc.kill()
        self._proc = None


class CodexBridge:
    """Codex JSONL bridge: one `codex exec` process per Telegram turn."""

    def __init__(self, model: str | None = None, session_id: str | None = None, cwd: Path | None = None):
        self.model = resolve_model("codex", model)
        self.session_id = session_id
        self.cwd = cwd or PROJECT_ROOT
        self.last_usage: dict = {}
        self._proc: asyncio.subprocess.Process | None = None
        self._lock = asyncio.Lock()

    @property
    def is_alive(self) -> bool:
        return self._proc is not None and self._proc.returncode is None

    async def send(self, message: str, on_delta: DeltaCallback | None = None, timeout: float = 600.0) -> str:
        async with self._lock:
            with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
                output_path = Path(f.name)
            try:
                proc = await asyncio.create_subprocess_exec(
                    *self._command(output_path),
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=str(self.cwd),
                    env={**os.environ, "NO_COLOR": "1"},
                    limit=STREAM_LIMIT,
                )
                self._proc = proc
                assert proc.stdin and proc.stdout
                proc.stdin.write(message.encode())
                await proc.stdin.drain()
                proc.stdin.close()
                await proc.stdin.wait_closed()

                text = await self._read_events(proc, output_path, on_delta, timeout)
                if await proc.wait() != 0:
                    err = (await proc.stderr.read()).decode(errors="replace").strip() if proc.stderr else ""
                    raise RuntimeError(err or "codex exec failed")
                return text
            finally:
                self._proc = None
                output_path.unlink(missing_ok=True)

    async def _read_events(
        self,
        proc: asyncio.subprocess.Process,
        output_path: Path,
        on_delta: DeltaCallback | None,
        timeout: float,
    ) -> str:
        parts: list[str] = []
        fallback = ""
        deadline = asyncio.get_event_loop().time() + timeout

        assert proc.stdout
        while True:
            remaining = deadline - asyncio.get_event_loop().time()
            if remaining <= 0:
                proc.kill()
                raise TimeoutError("codex exec timed out")

            try:
                line = await asyncio.wait_for(proc.stdout.readline(), timeout=remaining)
            except asyncio.TimeoutError:
                proc.kill()
                raise TimeoutError("codex exec timed out")
            if not line:
                break

            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            _append_event(CODEX_EVENT_LOG, event)

            etype = event.get("type")
            if etype == "thread.started":
                self.session_id = event.get("thread_id", self.session_id)
            elif etype == "turn.completed":
                self.last_usage = event.get("usage", {})

            delta = _codex_delta(event)
            if delta:
                parts.append(delta)
                if on_delta:
                    await on_delta(delta)

            completed = _codex_completed_text(event)
            if completed:
                fallback = completed

        final = output_path.read_text().strip() if output_path.exists() else ""
        return final or "".join(parts).strip() or fallback.strip()

    def _command(self, output_path: Path) -> list[str]:
        if self.session_id:
            cmd = ["codex", "exec", "resume", "--json", "--output-last-message", str(output_path)]
            if self.model:
                cmd += ["--model", self.model]
            return cmd + [self.session_id, "-"]

        cmd = [
            "codex",
            "exec",
            "--json",
            "--output-last-message",
            str(output_path),
            "--cd",
            str(self.cwd),
        ]
        if self.model:
            cmd += ["--model", self.model]
        return cmd + ["-"]

    async def stop(self) -> None:
        if self._proc and self._proc.returncode is None:
            self._proc.kill()
            await self._proc.wait()


def _codex_delta(event: dict) -> str:
    if event.get("type") in {"item.updated", "item.delta"}:
        item = event.get("item", {})
        delta = event.get("delta", {})
        return delta.get("text") or item.get("delta") or ""
    if event.get("type") == "content_block_delta":
        delta = event.get("delta", {})
        return delta.get("text", "") if delta.get("type") == "text_delta" else ""
    return ""


def _claude_delta(event: dict) -> str:
    delta = event.get("delta", {})
    if delta.get("type") != "text_delta":
        return ""
    return delta.get("text", "")


def _claude_message_text(event: dict) -> str:
    message = event.get("message", {})
    content = message.get("content", [])
    if isinstance(content, list):
        return "".join(block.get("text", "") for block in content if isinstance(block, dict))
    if isinstance(content, str):
        return content
    return ""


def _codex_completed_text(event: dict) -> str:
    if event.get("type") != "item.completed":
        return ""
    item = event.get("item", {})
    if item.get("type") != "agent_message":
        return ""
    return item.get("text") or item.get("content") or ""


def create_bridge(provider: AgentProvider, model: str | None = None, session_id: str | None = None) -> ClaudeBridge | CodexBridge:
    if provider == "claude":
        return ClaudeBridge(model=model, session_id=session_id)
    if provider == "codex":
        return CodexBridge(model=model, session_id=session_id)
    raise ValueError(f"Unknown provider: {provider}")
