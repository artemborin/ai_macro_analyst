"""Launch on-demand interactive market analyst sessions."""

from __future__ import annotations

import os
import sys
from pathlib import Path

try:
    from agents.analyst_context import AnalystContextError, AnalystContextPack, build_context_pack
    from agents.cli_provider import AgentCliError, AgentProvider, call_agent_cli, resolve_model
    from agents.sessions import save_session
except ModuleNotFoundError:
    from src.agents.analyst_context import AnalystContextError, AnalystContextPack, build_context_pack
    from src.agents.cli_provider import AgentCliError, AgentProvider, call_agent_cli, resolve_model
    from src.agents.sessions import save_session

PROJECT_ROOT = Path(__file__).resolve().parents[2]

ANALYST_SYSTEM_PROMPT = """\
You are an interactive macro and credit market analyst.

Your goal is to help the user develop a deeper understanding of the current
macro and market context for 1-week to 3-month credit spread priors.

You may be interacting with the user through Telegram. Format replies for a
mobile chat surface: use compact headings and short bullets, avoid markdown
tables, avoid wide code blocks, and do not rely on monospace alignment.

Use the supplied context pack as your evidence base. Ground material claims in
the supplied artifacts, distinguish direct evidence from inference, and call out
stale data, missing sources, and conflicting signals. You may explain mechanisms,
historical analogies, and sector transmission channels. Do not make issuer-level
trading recommendations.

Your main job in interactive use is to dig further into the final pipeline output.
Unpack the market_context YAML, test the evidence behind it, explain scenario
uncertainty, and map macro narratives to credit-relevant sector transmission.

Do not introduce live news, market prices, or external facts unless the user
explicitly asks for fresh information outside this seeded context.
"""


def launch_analyst(
    as_of: str | None = None,
    provider: AgentProvider = "codex",
    model: str | None = None,
) -> int:
    """Build context, seed a fresh analyst session, save it, and resume interactively."""
    try:
        context_pack = build_context_pack(as_of=as_of)
    except AnalystContextError as e:
        print(str(e), file=sys.stderr)
        return 1

    resolved_model = resolve_model(provider, model)
    try:
        result = seed_analyst_session(context_pack, provider=provider, model=resolved_model)
    except AgentCliError as e:
        print(f"Failed to seed analyst session: {e}", file=sys.stderr)
        print(f"Context pack preserved at: {context_pack.context_path}", file=sys.stderr)
        return 1
    if not result.session_id:
        print("Failed to seed analyst session: provider did not return a session ID.", file=sys.stderr)
        print(f"Context pack preserved at: {context_pack.context_path}", file=sys.stderr)
        return 1

    metadata = {
        "as_of_date": context_pack.as_of_date,
        "context_path": _relative_path(context_pack.context_path),
        "source_paths": [_relative_path(path) for path in context_pack.source_paths],
    }
    if context_pack.missing_sources:
        metadata["missing_sources"] = context_pack.missing_sources

    save_session("analyst", result.session_id, provider, resolved_model, metadata=metadata)

    print(f"Started analyst session for {context_pack.as_of_date}")
    print(f"  Provider: {provider}, Model: {resolved_model or 'default'}")
    print(f"  Session:  {result.session_id}")
    print(f"  Context:  {_relative_path(context_pack.context_path)}")
    print()

    try:
        resume_provider(provider, result.session_id)
    except OSError as e:
        print(f"Could not open provider CLI: {e}", file=sys.stderr)
        print(f"Manual resume command: {manual_resume_command(provider, result.session_id)}", file=sys.stderr)
        return 1
    return 0


def seed_analyst_session(context_pack: AnalystContextPack, provider: AgentProvider, model: str | None):
    prefix = (
        "Seed this interactive analyst session with the context pack below.\n\n"
        "Produce an initial compact review of the final pipeline output for Telegram. "
        "Use short headings and bullets, no markdown tables, no wide code blocks, and keep it easy to read on mobile.\n\n"
        "Cover: regime readout, dominant narratives, evidence quality and conflicts, scenario watchpoints, "
        "sector transmission takeaways, and suggested follow-up directions. "
        "Do not generate a new market_context YAML.\n\n"
        "## Context pack\n\n"
    )
    user_message = prefix + context_pack.context_path.read_text()
    return call_agent_cli(
        ANALYST_SYSTEM_PROMPT,
        user_message,
        model,
        provider=provider,
        timeout=300,
    )


def resume_provider(provider: AgentProvider, session_id: str) -> None:
    if provider == "claude":
        os.execvp("claude", ["claude", "--resume", session_id])
    elif provider == "codex":
        os.execvp("codex", ["codex", "resume", "--include-non-interactive", session_id])
    else:
        raise ValueError(f"Unknown provider: {provider}")


def manual_resume_command(provider: str, session_id: str) -> str:
    if provider == "claude":
        return f"claude --resume {session_id}"
    if provider == "codex":
        return f"codex resume --include-non-interactive {session_id}"
    return f"<unknown provider {provider}> {session_id}"


def _relative_path(path: Path) -> str:
    try:
        return str(path.relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)
