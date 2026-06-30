"""Shared CLI adapter for non-interactive LLM agent calls."""

import dataclasses
import json
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Literal

AgentProvider = Literal["claude", "codex"]

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODELS: dict[AgentProvider, str | None] = {
    "claude": "claude-sonnet-4-6",
    "codex": "gpt-5.5",
}


@dataclasses.dataclass
class AgentResult:
    text: str
    session_id: str
    provider: AgentProvider
    input_tokens: int | None = None
    output_tokens: int | None = None


class AgentCliError(RuntimeError):
    """Raised when an external agent CLI exits unsuccessfully."""


def call_agent_cli(
    system_prompt: str,
    user_message: str,
    model: str | None,
    provider: AgentProvider = "codex",
    timeout: int = 300,
    session_id: str | None = None,
) -> AgentResult:
    model = resolve_model(provider, model)
    if session_id is None:
        session_id = str(uuid.uuid4())
    if provider == "claude":
        return _call_claude(system_prompt, user_message, model, timeout, session_id)
    if provider == "codex":
        return _call_codex(system_prompt, user_message, model, timeout)
    raise ValueError(f"Unsupported agent provider: {provider}")


def resolve_model(provider: AgentProvider, model: str | None = None) -> str | None:
    if model:
        return model
    try:
        return DEFAULT_MODELS[provider]
    except KeyError as e:
        raise ValueError(f"Unsupported agent provider: {provider}") from e


def _call_claude(
    system_prompt: str, user_message: str | None, model: str | None, timeout: int, session_id: str,
) -> AgentResult:
    if model is None:
        raise ValueError("Claude provider requires a model")
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        f.write(system_prompt)
        system_path = Path(f.name)

    try:
        result = subprocess.run(
            [
                "claude",
                "-p",
                "--model",
                model,
                "--system-prompt-file",
                str(system_path),
                "--output-format",
                "json",
                "--session-id",
                session_id,
            ],
            input=user_message,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            raise AgentCliError(f"claude CLI failed (exit {result.returncode}): {result.stderr}")

        try:
            data = json.loads(result.stdout)
            text = data.get("result", "").strip()
            sid = data.get("session_id", session_id)
            usage = data.get("usage", {})
            return AgentResult(
                text=text,
                session_id=sid,
                provider="claude",
                input_tokens=usage.get("input_tokens"),
                output_tokens=usage.get("output_tokens"),
            )
        except (json.JSONDecodeError, KeyError):
            return AgentResult(text=result.stdout.strip(), session_id=session_id, provider="claude")
    finally:
        system_path.unlink(missing_ok=True)


def _call_codex(system_prompt: str, user_message: str, model: str | None, timeout: int) -> AgentResult:
    prompt = "\n\n".join(
        [
            "Follow the system instructions below exactly. Return only the requested final answer.",
            "Do not inspect or modify files. Use only the input included in this prompt.",
            "## System instructions",
            system_prompt,
            "## User input",
            user_message,
        ]
    )

    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
        output_path = Path(f.name)

    try:
        cmd = [
            "codex",
            "exec",
            "--cd",
            str(PROJECT_ROOT),
            "--sandbox",
            "read-only",
            "--json",
            "--output-last-message",
            str(output_path),
            "-",
        ]
        if model:
            cmd[2:2] = ["--model", model]

        result = subprocess.run(
            cmd,
            input=prompt,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if result.returncode != 0:
            details = _format_cli_failure(result.stderr, result.stdout)
            raise AgentCliError(f"codex CLI failed (exit {result.returncode}): {details}")

        session_id = ""
        input_tokens = None
        output_tokens = None
        for line in result.stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "thread.started":
                session_id = event.get("thread_id", "")
            if event.get("type") == "turn.completed":
                usage = event.get("usage", {})
                input_tokens = usage.get("input_tokens")
                output_tokens = usage.get("output_tokens")

        text = output_path.read_text().strip()
        if not text:
            for line in reversed(result.stdout.splitlines()):
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "item.completed":
                    text = event.get("item", {}).get("text", "")
                    break

        return AgentResult(
            text=text,
            session_id=session_id,
            provider="codex",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
    finally:
        output_path.unlink(missing_ok=True)


def _format_cli_failure(stderr: str, stdout: str, max_chars: int = 4000) -> str:
    parts = []
    if stderr.strip():
        parts.append(f"stderr:\n{stderr.strip()}")
    if stdout.strip():
        parts.append(f"stdout:\n{stdout.strip()[-max_chars:]}")
    return "\n".join(parts) if parts else "(no stdout/stderr captured)"
