"""Session storage for resumable agent conversations."""

from datetime import datetime
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SESSIONS_DIR = PROJECT_ROOT / "data" / "sessions"
SESSIONS_FILE = SESSIONS_DIR / "sessions.yaml"


def save_session(
    agent: str,
    session_id: str,
    provider: str,
    model: str | None,
    metadata: dict | None = None,
) -> None:
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    sessions = _load_all()
    record = {
        "agent": agent,
        "session_id": session_id,
        "provider": provider,
        "model": model or "",
        "date": datetime.now().strftime("%Y-%m-%d"),
        "timestamp": datetime.now().isoformat(timespec="seconds"),
    }
    if metadata:
        record.update(metadata)
    sessions.append(record)
    with open(SESSIONS_FILE, "w") as f:
        yaml.dump(sessions, f, default_flow_style=False, sort_keys=False)


def get_latest_session(agent: str | None = None, provider: str | None = None) -> dict | None:
    sessions = list_sessions(agent=agent, provider=provider, limit=1)
    return sessions[0] if sessions else None


def list_sessions(
    agent: str | None = None, provider: str | None = None, limit: int = 10,
) -> list[dict]:
    sessions = _load_all()
    if agent:
        sessions = [s for s in sessions if s["agent"] == agent]
    if provider:
        sessions = [s for s in sessions if s["provider"] == provider]
    sessions.sort(key=lambda s: s.get("timestamp", ""), reverse=True)
    return sessions[:limit]


def _load_all() -> list[dict]:
    if not SESSIONS_FILE.exists():
        return []
    with open(SESSIONS_FILE) as f:
        data = yaml.safe_load(f)
    return data if isinstance(data, list) else []
