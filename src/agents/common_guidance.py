"""Shared prompt guidance for all agent surfaces."""

from __future__ import annotations

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
COMMON_GUIDANCE_PATH = PROJECT_ROOT / "docs" / "agent_guidance" / "common_mistakes.md"


def load_common_guidance(path: Path | None = None) -> str:
    """Return shared agent guidance, or an empty string if it is unavailable."""
    guidance_path = path or COMMON_GUIDANCE_PATH
    if not guidance_path.exists():
        return ""
    return guidance_path.read_text().strip()


def render_common_guidance_section(path: Path | None = None) -> str:
    """Render shared guidance as a prompt section."""
    guidance = load_common_guidance(path)
    if not guidance:
        return ""
    return "## Common agent guidance\n\n" + guidance


def common_guidance_source_path(path: Path | None = None) -> Path | None:
    """Return the guidance source path when present."""
    guidance_path = path or COMMON_GUIDANCE_PATH
    return guidance_path if guidance_path.exists() else None
