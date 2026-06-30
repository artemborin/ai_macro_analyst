"""Prompt diagnostics and sidecar manifests for agent calls."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROMPT_CONTEXT_DIR = PROJECT_ROOT / "data" / "prompt_context"
WARNING_CHARS = 25_000
STRONG_WARNING_CHARS = 60_000


def build_prompt_metadata(
    agent: str,
    system_prompt: str,
    user_message: str,
    as_of: str | None = None,
    context: dict[str, Any] | None = None,
    source_paths: list[str] | None = None,
    omitted_context: list[str] | None = None,
) -> dict:
    total_chars = len(system_prompt) + len(user_message)
    warnings = []
    if total_chars > STRONG_WARNING_CHARS:
        warnings.append(
            f"Prompt is {total_chars:,} chars, above {STRONG_WARNING_CHARS:,}; latency or timeout risk is high."
        )
    elif total_chars > WARNING_CHARS:
        warnings.append(
            f"Prompt is {total_chars:,} chars, above {WARNING_CHARS:,}; latency may increase."
        )

    return {
        "agent": agent,
        "as_of": as_of or datetime.today().strftime("%Y-%m-%d"),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "prompt_chars": {
            "system": len(system_prompt),
            "user": len(user_message),
            "total": total_chars,
            "warning_threshold": WARNING_CHARS,
            "strong_warning_threshold": STRONG_WARNING_CHARS,
        },
        "warnings": warnings,
        "context": context or {},
        "omitted_context": omitted_context or [],
        "source_paths": source_paths or [],
    }


def save_prompt_manifest(metadata: dict, output_dir: Path = PROMPT_CONTEXT_DIR) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    agent = metadata.get("agent", "agent")
    as_of = metadata.get("as_of") or datetime.today().strftime("%Y-%m-%d")
    path = output_dir / f"{agent}_{as_of}.yaml"
    with open(path, "w") as f:
        yaml.dump(metadata, f, default_flow_style=False, sort_keys=False, allow_unicode=True, width=120)
    return path
