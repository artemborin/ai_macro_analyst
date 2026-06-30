"""Resume or launch agent sessions interactively.

Usage:
    python -m agents.chat stance          # resume latest stance session
    python -m agents.chat market          # resume latest market session
    python -m agents.chat news            # resume latest news session
    python -m agents.chat analyst         # spawn a fresh seeded analyst session
    python -m agents.chat analyst --resume # resume latest analyst session
    python -m agents.chat --latest        # resume the most recent session of any agent
    python -m agents.chat --list          # list recent sessions
"""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from agents.analyst_session import launch_analyst
from agents.sessions import get_latest_session, list_sessions

AGENTS = ["stance", "news", "market", "analyst"]


def _resume_claude(session_id: str) -> None:
    os.execvp("claude", ["claude", "--resume", session_id])


def _resume_codex(session_id: str) -> None:
    os.execvp("codex", ["codex", "resume", "--include-non-interactive", session_id])


def main() -> int:
    parser = argparse.ArgumentParser(description="Resume or launch agent sessions interactively")
    parser.add_argument("agent", nargs="?", choices=AGENTS,
                        help="Agent whose session to resume")
    parser.add_argument("--agent-provider", choices=["claude", "codex"], default=None,
                        help="Filter by provider")
    parser.add_argument("--model", default=None, help="Model for a fresh analyst session")
    parser.add_argument("--as-of", default=None, help="Market context date for a fresh analyst session")
    parser.add_argument("--resume", action="store_true", help="Resume latest analyst session instead of spawning one")
    parser.add_argument("--latest", action="store_true",
                        help="Resume the most recent session regardless of agent")
    parser.add_argument("--list", action="store_true", help="List recent sessions")
    parser.add_argument("--limit", type=int, default=10, help="Number of sessions to list")
    args = parser.parse_args()

    if args.list:
        sessions = list_sessions(agent=args.agent, provider=args.agent_provider, limit=args.limit)
        if not sessions:
            print("No sessions found.")
            return 0
        for s in sessions:
            extra = f"  as_of={s['as_of_date']}" if s.get("as_of_date") else ""
            print(f"  {s['date']}  {s['agent']:8s}  {s['provider']:6s}  {s['model']:20s}  {s['session_id']}{extra}")
        return 0

    if args.as_of and args.agent != "analyst":
        parser.error("--as-of is only supported for analyst sessions")
    if args.model and args.agent != "analyst":
        parser.error("--model is only supported when spawning analyst sessions")
    if args.resume and args.agent != "analyst":
        parser.error("--resume is only needed for analyst sessions")
    if args.agent == "analyst" and args.resume and (args.as_of or args.model):
        parser.error("--as-of and --model only apply when spawning a fresh analyst session")
    if args.latest and (args.as_of or args.model or args.resume):
        parser.error("--latest cannot be combined with --as-of, --model, or --resume")

    if args.agent == "analyst" and not args.resume and not args.latest:
        provider = args.agent_provider or "codex"
        return launch_analyst(as_of=args.as_of, provider=provider, model=args.model)

    if not args.agent and not args.latest:
        parser.error("specify an agent name (stance/news/market/analyst) or use --latest")

    session = get_latest_session(
        agent=args.agent if not args.latest else None,
        provider=args.agent_provider,
    )
    if session is None:
        agent_label = args.agent or "any agent"
        print(f"No session found for {agent_label}. Run the pipeline first.", file=sys.stderr)
        return 1

    print(f"Resuming {session['agent']} session from {session['date']}")
    print(f"  Provider: {session['provider']}, Model: {session['model']}")
    print(f"  Session:  {session['session_id']}")
    print()

    provider = session["provider"]
    sid = session["session_id"]

    if provider == "claude":
        _resume_claude(sid)
    elif provider == "codex":
        _resume_codex(sid)
    else:
        print(f"Unknown provider: {provider}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
