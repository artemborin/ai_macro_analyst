"""Agent: News Context Updater.

Reads the current news context document and the latest news digest,
and returns an updated news context tracking active macro-news themes
with trajectory and evidence.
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
NEWS_CONTEXT_DIR = PROJECT_ROOT / "data" / "news_context"
NEWS_DIGEST_DIR = PROJECT_ROOT / "data" / "news" / "digests"
AGENT_GUIDANCE_PATH = PROJECT_ROOT / "docs" / "agent_guidance" / "common_mistakes.md"

DEFAULT_PROVIDER: AgentProvider = "codex"
DEFAULT_MODEL = None

SYSTEM_PROMPT = """\
You are a macro-news analyst. Your job is to maintain a structured news \
context document that tracks active macro-relevant themes emerging from \
news coverage. This document will be consumed by a downstream market \
context synthesizer that produces credit signals.

## Your task

You receive:
1. The current news context document (YAML) — may be empty on first run
2. A new news digest with classified and scored items from macro-relevant \
RSS feeds

You must return an updated news context document reflecting any new \
information.

## News context document structure

```yaml
as_of: "YYYY-MM-DD"

active_themes:
  - id: short_snake_case_slug
    topic: topic_from_classification
    status: escalating | stable | de-escalating
    first_seen: "YYYY-MM-DD"
    summary: "one sentence describing the current state"
    trajectory: "one sentence: how this has evolved over recent days/weeks"
    key_evidence:
      - "YYYY-MM-DD: headline or key fact"
    impact_assessment:
      channels:
        - channel_name
      sectors:
        - sector_name
      severity: low | medium | high

recent_items:
  - date: "YYYY-MM-DD"
    title: "headline"
    source: "source name"
    topics:
      - topic
    relevance: high | medium | low
```

## Rules

### What creates a new active theme
- 2 or more news items in the same topic area within the current digest
- OR 1 item with a score of 8 or higher (high-relevance event)
- Each theme must have a stable snake_case id that persists across updates \
(e.g. strait_of_hormuz_escalation, china_property_stress)

### What escalates a theme (status → escalating)
- New high-score items confirming or intensifying the theme
- Multiple independent sources covering the same development
- Theme items increasing in frequency vs. prior updates

### What stabilises a theme (status → stable)
- Continued coverage but no new escalation
- Mixed signals (some items positive, some negative)

### What de-escalates a theme (status → de-escalating)
- No new items matching the theme for 3+ days
- Items suggesting resolution or containment

### What resolves a theme (remove from active_themes)
- No new items for 7+ days
- Explicit resolution in news (e.g. ceasefire, deal reached, crisis averted)
- When removing a theme, do not mention it in the output at all

### Theme management
- Maximum 10 active themes at any time
- If over the cap, remove the oldest themes with severity=low first
- Merge closely related themes rather than tracking them separately \
(e.g. "Red Sea shipping" and "Suez Canal disruption" → single theme)
- Use the topic field from the digest classification when available

### recent_items management
- Keep the 20 most recent items across all topics
- When over 20, drop the oldest items first
- Set relevance based on score: >= 8 → high, 5-7 → medium, < 5 → low

### severity classification
- high: theme likely to move credit spreads, rates, or risk appetite \
within days; multiple high-score items; direct market impact channels
- medium: theme is relevant but not yet driving immediate repricing; \
moderate score items; indirect or delayed impact
- low: theme is on the radar but impact is uncertain or distant; \
single low-score item; watch-list level

### impact_assessment
- channels and sectors should come from the digest items' impact_channels \
and affected_sectors fields where available
- When multiple items contribute to a theme, aggregate the union of their \
channels and sectors

## Output format

Return ONLY the complete updated news context YAML document. No commentary, \
no markdown fences, no explanation. Start with "as_of:" and end with the \
last field.

If no digest items are provided or none are relevant, return the previous \
document with only as_of updated and themes aged appropriately (check for \
de-escalation or resolution based on time elapsed).

If this is the first run (empty or missing previous context), create a \
new document from the digest alone.

IMPORTANT: All string values that contain colons must be wrapped in double \
quotes. For example: title: "Iran's Strait of Hormuz Toll: What It Means"

## Critical constraints

- Do not invent themes not supported by items in the digest
- Every theme must cite at least one specific item as evidence
- Do not speculate about market impact beyond what the items suggest
- If a digest item's topic does not match any existing theme and does not \
meet the threshold for a new theme, log it in recent_items only
- Preserve theme ids across updates — if a theme existed in the previous \
context and is still active, keep the same id
- Do not duplicate information already tracked in the central bank stance \
document (Fed/ECB policy decisions, speeches) — focus on broader macro \
news: geopolitical events, commodity shocks, trade policy, financial \
stress, sovereign risk, credit market developments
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


def _find_latest_file(dir_path: Path, prefix: str) -> Path | None:
    if not dir_path.exists():
        return None
    files = sorted(dir_path.glob(f"{prefix}*.yaml"), reverse=True)
    return files[0] if files else None


def build_user_message(context_path: Path | None, digest_path: Path) -> str:
    if context_path and context_path.exists():
        with open(context_path) as f:
            context_yaml = f.read()
    else:
        context_yaml = "(no previous context — first run, create from scratch)"

    with open(digest_path) as f:
        digest_yaml = f.read()

    return "\n\n".join(section for section in [
        render_common_guidance_section(AGENT_GUIDANCE_PATH),
        "## Current news context document\n",
        context_yaml,
        "\n## New news digest\n",
        digest_yaml,
    ] if section)


def run(
    context_path: Path | None = None,
    digest_path: Path | None = None,
    model: str | None = DEFAULT_MODEL,
    provider: AgentProvider = DEFAULT_PROVIDER,
    dry_run: bool = False,
) -> dict:
    if context_path is None:
        context_path = NEWS_CONTEXT_DIR / "news_context_current.yaml"

    if digest_path is None:
        digest_path = _find_latest_file(NEWS_DIGEST_DIR, "macro_news_digest_")
        if digest_path is None:
            print("Error: no news digest found. Run the news pipeline first.", file=sys.stderr)
            sys.exit(1)

    user_message = build_user_message(context_path, digest_path)
    guidance_path = common_guidance_source_path(AGENT_GUIDANCE_PATH)
    prompt_metadata = build_prompt_metadata(
        "news",
        SYSTEM_PROMPT,
        user_message,
        as_of=datetime.today().strftime("%Y-%m-%d"),
        source_paths=[
            str(path)
            for path in (context_path, digest_path, guidance_path)
            if path is not None and path.exists()
        ],
    )
    prompt_manifest_path = save_prompt_manifest(prompt_metadata)

    if dry_run:
        print("=== SYSTEM PROMPT ===")
        print(SYSTEM_PROMPT)
        print(f"\n=== USER MESSAGE ({len(user_message)} chars) ===")
        print(user_message)
        print(f"\n=== Prompt manifest: {prompt_manifest_path} ===")
        return {}

    resolved_model = resolve_model(provider, model)
    agent_result = call_agent_cli(SYSTEM_PROMPT, user_message, resolved_model, provider=provider, timeout=300)

    news_context = _parse_yaml_resilient(agent_result.text)

    save_session("news", agent_result.session_id, provider, resolved_model)

    return {
        "news_context": news_context,
        "raw_output": agent_result.text,
        "model": resolved_model,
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


def save_news_context(news_context: dict, output_dir: Path | None = None) -> tuple[Path, Path]:
    news_context_dir = output_dir or NEWS_CONTEXT_DIR
    news_context_dir.mkdir(parents=True, exist_ok=True)

    current_path = news_context_dir / "news_context_current.yaml"
    as_of = news_context.get("as_of", datetime.today().strftime("%Y-%m-%d"))
    archive_path = news_context_dir / f"news_context_{as_of}.yaml"

    if current_path.exists():
        shutil.copy2(current_path, current_path.with_suffix(".yaml.bak"))

    for path in (current_path, archive_path):
        with open(path, "w") as f:
            yaml.dump(news_context, f, default_flow_style=False, sort_keys=False, allow_unicode=True, width=120)

    return current_path, archive_path


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Run the news context updater agent")
    parser.add_argument("--agent-provider", choices=["claude", "codex"], default=DEFAULT_PROVIDER)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--news-context", type=Path, default=None)
    parser.add_argument("--digest", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true", help="Print prompt without calling CLI")
    args = parser.parse_args()

    print(
        "Running news context updater "
        f"(provider={args.agent_provider}, model={resolve_model(args.agent_provider, args.model)})..."
    )

    result = run(
        context_path=args.news_context,
        digest_path=args.digest,
        model=args.model,
        provider=args.agent_provider,
        dry_run=args.dry_run,
    )

    if args.dry_run:
        return

    news_context = result["news_context"]
    if "_parse_error" in news_context:
        print(f"Parse error: {news_context['_parse_error']}", file=sys.stderr)
        error_path = NEWS_CONTEXT_DIR / "news_context_error.txt"
        error_path.parent.mkdir(parents=True, exist_ok=True)
        with open(error_path, "w") as f:
            f.write(result["raw_output"])
        print(f"Raw output saved to {error_path}")
        sys.exit(1)

    current_path, archive_path = save_news_context(news_context, output_dir=args.output_dir)
    themes = news_context.get("active_themes", [])
    print(f"Updated: {current_path}")
    print(f"Active themes: {len(themes)}")
    for t in themes:
        print(f"  - {t.get('id')} ({t.get('status')}, severity={t.get('impact_assessment', {}).get('severity', '?')})")


if __name__ == "__main__":
    main()
