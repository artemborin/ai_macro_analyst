"""Agent 1: Central Bank Stance Updater.

Reads new Fed/ECB RSS items and updates the stance document.
Runs daily via a configured LLM CLI provider in non-interactive mode.
"""

import shutil
import sys
from datetime import datetime
from pathlib import Path

import yaml

try:
    from agents.cli_provider import AgentProvider, call_agent_cli, resolve_model
    from agents.common_guidance import common_guidance_source_path, render_common_guidance_section
    from agents.prompt_context import build_prompt_metadata, save_prompt_manifest
    from agents.sessions import save_session
except ModuleNotFoundError:
    try:
        from cli_provider import AgentProvider, call_agent_cli, resolve_model
        from common_guidance import common_guidance_source_path, render_common_guidance_section
        from prompt_context import build_prompt_metadata, save_prompt_manifest
        from sessions import save_session
    except ModuleNotFoundError:
        from src.agents.cli_provider import AgentProvider, call_agent_cli, resolve_model
        from src.agents.common_guidance import common_guidance_source_path, render_common_guidance_section
        from src.agents.prompt_context import build_prompt_metadata, save_prompt_manifest
        from src.agents.sessions import save_session

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STANCE_DIR = PROJECT_ROOT / "data" / "stance"
RSS_DIR = PROJECT_ROOT / "data" / "rss"
AGENT_GUIDANCE_PATH = PROJECT_ROOT / "docs" / "agent_guidance" / "common_mistakes.md"

DEFAULT_PROVIDER: AgentProvider = "codex"
DEFAULT_MODEL = None
MAX_TEXT_CHARS = {
    "fomc_statement": 2500,
    "fomc_minutes": 3000,
    "monetary_policy_decision": 2500,
    "press_conference": 3000,
    "speech": 1500,
    "press_release": 1000,
    "governing_council_decisions": 1000,
    "discount_rate": 500,
}

SYSTEM_PROMPT = """\
You are a central bank communication analyst. Your job is to maintain a \
structured stance document that tracks the current policy posture of the \
Federal Reserve and the European Central Bank.

## Your task

You receive:
1. The current stance document (YAML)
2. New RSS items from Fed and ECB feeds, some with full text

You must return an updated stance document reflecting any new information.

## Stance document structure

```yaml
as_of: "YYYY-MM-DD"
fed:
  policy_rate: "X.XX-X.XX"
  last_decision: "hold/cut/hike (YYYY-MM-DD)"
  bias: hawkish | mildly_hawkish | neutral | mildly_dovish | dovish
  key_themes:
    - theme 1 (one line each, max 5)
  forward_guidance: "one sentence summary of current forward guidance"
  dissents: "none" or "X dissented in favor of Y"
  recent_items:
    - date: YYYY-MM-DD
      type: fomc_statement | speech | fomc_minutes | ...
      speaker: Name (if speech)
      summary: one sentence
  stance_trajectory: "one sentence: direction of travel over last 1-3 months"
ecb:
  # same structure
```

## Rules

### What changes the top-level fields (bias, key_themes, forward_guidance)
- FOMC/ECB rate decisions always update policy_rate, last_decision, and bias
- FOMC statements and ECB monetary policy decisions always update forward_guidance
- Speeches by Chair/President (Powell, Lagarde) or Vice Chair/VP (Jefferson, \
de Guindos) can shift bias and key_themes if they signal a change from \
current stance
- Speeches by Governors/Board members (Waller, Bowman, Cook, Barr, Kugler, \
Lane, Schnabel, Elderson, Cipollone, Buch) can shift bias if 2+ move in the \
same direction or if the content directly contradicts current stance
- FOMC minutes can update key_themes and refine forward_guidance
- Regional Fed president speeches and ECB press releases rarely change \
top-level fields — log them in recent_items but only update if exceptionally \
significant

### What does NOT change top-level fields
- Speeches about regulation, fintech, climate, financial inclusion, consumer \
protection, or operational topics — these are not monetary policy signals
- Procedural announcements (discount rate meetings, technical adjustments)
- Data releases from ECB (surveys, statistics) unless they contain explicit \
policy commentary

### Bias classification
- hawkish: actively signaling tightening or resistance to easing
- mildly_hawkish: comfortable with current restrictive stance, no urgency to ease
- neutral: genuinely data-dependent, no directional lean
- mildly_dovish: leaning toward easing, watching for confirmation
- dovish: actively signaling easing or urgency to cut

### recent_items management
- Keep items from the last 90 days
- Cap at 15 items per central bank
- When over the cap, drop the oldest non-decision items first
- FOMC statements, ECB rate decisions, and FOMC minutes are the last to be dropped

### stance_trajectory
- Summarize the direction over the last 1-3 months
- Examples: "steady hawkish hold since January", "gradual dovish shift — \
three governors signaled openness to cuts in May", "mixed — statement hawkish \
but minutes revealed debate"

## Output format

Return ONLY the complete updated stance YAML document. No commentary, no \
markdown fences, no explanation. Start with "as_of:" and end with the last \
field. If nothing meaningful changed, return the document with only as_of \
updated.

IMPORTANT: All string values that contain colons must be wrapped in double \
quotes. For example: summary: "SESFOD survey (Dec 2025): terms eased"

## Critical constraints

- Do not invent information not present in the items provided
- Do not speculate about future policy moves
- If an item's full text is not provided, base your assessment on the title only
- If you are uncertain whether something constitutes a shift, err on the side \
of not changing the top-level fields — log the item and note the ambiguity \
in the summary
"""


def _parse_yaml_resilient(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1]
    if text.endswith("```"):
        text = text.rsplit("```", 1)[0]
    text = text.strip()

    try:
        return yaml.safe_load(text)
    except yaml.YAMLError:
        pass

    import re
    fixed_lines = []
    for line in text.split("\n"):
        match = re.match(r'^(\s*(?:-\s+)?\w[\w\s]*?:\s+)(.+)$', line)
        if match:
            key_part, value = match.group(1), match.group(2)
            if ':' in value and not (value.startswith('"') or value.startswith("'")):
                value = f'"{value}"'
            fixed_lines.append(key_part + value)
        else:
            fixed_lines.append(line)
    fixed = "\n".join(fixed_lines)

    try:
        return yaml.safe_load(fixed)
    except yaml.YAMLError as e:
        print(f"Warning: YAML parse failed even after fix attempt: {e}", file=sys.stderr)
        return {"_raw": text, "_parse_error": str(e)}


def _truncate_text(text: str, item_type: str) -> str:
    limit = MAX_TEXT_CHARS.get(item_type, 5000)
    if len(text) <= limit:
        return text
    return text[:limit] + "\n[... truncated]"


def _item_priority(item: dict) -> tuple[int, str]:
    item_type = item.get("type", "")
    if item_type in {"fomc_statement", "monetary_policy_decision", "press_conference"}:
        priority = 0
    elif item_type in {"fomc_minutes", "speech"}:
        priority = 1
    else:
        priority = 2
    return priority, str(item.get("date", ""))


def _format_rss_items(rss_data: dict) -> str:
    if not rss_data or not rss_data.get("items"):
        return "(no items)"

    parts = []
    for item in rss_data["items"]:
        lines = [
            f"date: {item.get('date', 'unknown')}",
            f"type: {item.get('type', 'unknown')}",
            f"title: {item.get('title', 'untitled')}",
        ]
        if "speaker" in item:
            lines.append(f"speaker: {item['speaker']}")
        if "description" in item:
            lines.append(f"description: {item['description']}")
        if "full_text" in item:
            truncated = _truncate_text(item["full_text"], item.get("type", ""))
            indented = "\n".join(f"  {line}" for line in truncated.splitlines())
            lines.append(f"full_text: |\n{indented}")

        formatted_lines = []
        for line in lines:
            formatted_lines.extend(f"  {subline}" for subline in line.splitlines())
        parts.append("\n".join(formatted_lines))

    return "\n---\n".join(parts)


def build_user_message(stance_path: Path, fed_rss_path: Path | None, ecb_rss_path: Path | None) -> str:
    with open(stance_path) as f:
        stance_yaml = f.read()

    fed_data = None
    ecb_data = None
    if fed_rss_path and fed_rss_path.exists():
        with open(fed_rss_path) as f:
            fed_data = yaml.safe_load(f)
    if ecb_rss_path and ecb_rss_path.exists():
        with open(ecb_rss_path) as f:
            ecb_data = yaml.safe_load(f)

    parts = [
        render_common_guidance_section(AGENT_GUIDANCE_PATH),
        "## Current stance document\n",
        stance_yaml,
        "\n## New Fed items\n",
        _format_rss_items(fed_data),
        "\n## New ECB items\n",
        _format_rss_items(ecb_data),
    ]

    return "\n".join(part for part in parts if part)


def run(
    stance_path: Path | None = None,
    fed_rss_path: Path | None = None,
    ecb_rss_path: Path | None = None,
    model: str | None = DEFAULT_MODEL,
    provider: AgentProvider = DEFAULT_PROVIDER,
    dry_run: bool = False,
) -> dict:
    if stance_path is None:
        stance_path = STANCE_DIR / "stance_current.yaml"

    if fed_rss_path is None or ecb_rss_path is None:
        today = datetime.today().strftime("%Y-%m-%d")
        if fed_rss_path is None:
            fed_rss_path = RSS_DIR / f"fed_{today}.yaml"
        if ecb_rss_path is None:
            ecb_rss_path = RSS_DIR / f"ecb_{today}.yaml"

    user_message = build_user_message(stance_path, fed_rss_path, ecb_rss_path)
    guidance_path = common_guidance_source_path(AGENT_GUIDANCE_PATH)
    prompt_metadata = build_prompt_metadata(
        "stance",
        SYSTEM_PROMPT,
        user_message,
        as_of=datetime.today().strftime("%Y-%m-%d"),
        source_paths=[
            str(path)
            for path in (stance_path, fed_rss_path, ecb_rss_path, guidance_path)
            if path is not None and path.exists()
        ],
    )
    prompt_manifest_path = save_prompt_manifest(prompt_metadata)

    if dry_run:
        print("=== SYSTEM PROMPT ===")
        print(SYSTEM_PROMPT)
        print("\n=== USER MESSAGE ===")
        print(user_message)
        print(f"\n=== Total user message length: {len(user_message)} chars ===")
        print(f"=== Prompt manifest: {prompt_manifest_path} ===")
        return {}

    resolved_model = resolve_model(provider, model)
    agent_result = call_agent_cli(SYSTEM_PROMPT, user_message, resolved_model, provider=provider, timeout=300)

    updated_stance = _parse_yaml_resilient(agent_result.text)

    save_session("stance", agent_result.session_id, provider, resolved_model)

    return {
        "stance": updated_stance,
        "raw_output": agent_result.text,
        "model": resolved_model or "default",
        "provider": provider,
        "session_id": agent_result.session_id,
        "input_tokens": agent_result.input_tokens,
        "output_tokens": agent_result.output_tokens,
        "input_chars": len(user_message),
        "output_chars": len(agent_result.text),
        "system_chars": len(SYSTEM_PROMPT),
        "prompt_chars": prompt_metadata["prompt_chars"],
        "prompt_warnings": prompt_metadata["warnings"],
        "prompt_manifest": str(prompt_manifest_path),
    }


def save_stance(stance: dict, output_dir: Path | None = None) -> tuple[Path, Path]:
    stance_dir = output_dir or STANCE_DIR
    stance_dir.mkdir(parents=True, exist_ok=True)

    current_path = stance_dir / "stance_current.yaml"
    archive_path = stance_dir / f"stance_{stance.get('as_of', 'unknown')}.yaml"

    if current_path.exists():
        shutil.copy2(current_path, current_path.with_suffix(".yaml.bak"))

    for path in (current_path, archive_path):
        with open(path, "w") as f:
            yaml.dump(stance, f, default_flow_style=False, sort_keys=False, allow_unicode=True, width=120)

    return current_path, archive_path


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Run the stance updater agent")
    parser.add_argument("--agent-provider", choices=["claude", "codex"], default=DEFAULT_PROVIDER)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--fed-rss", type=Path, default=None)
    parser.add_argument("--ecb-rss", type=Path, default=None)
    parser.add_argument("--stance", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true", help="Print prompt without calling CLI")
    args = parser.parse_args()

    print(
        "Running stance updater "
        f"(provider={args.agent_provider}, model={resolve_model(args.agent_provider, args.model)})..."
    )

    result = run(
        stance_path=args.stance,
        fed_rss_path=args.fed_rss,
        ecb_rss_path=args.ecb_rss,
        model=args.model,
        provider=args.agent_provider,
        dry_run=args.dry_run,
    )

    if args.dry_run:
        return

    stance = result["stance"]
    if "_parse_error" in stance:
        print(f"Parse error: {stance['_parse_error']}", file=sys.stderr)
        error_path = STANCE_DIR / "stance_error.txt"
        with open(error_path, "w") as f:
            f.write(result["raw_output"])
        print(f"Raw output saved to {error_path}")
        sys.exit(1)

    current_path, archive_path = save_stance(stance, output_dir=args.output_dir)
    print(f"Updated: {current_path}")
    print(f"Archived: {archive_path}")


if __name__ == "__main__":
    main()
