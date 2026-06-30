"""Agent 2: Market Context Synthesizer.

Combines the central bank stance document with pre-computed market statistics
and narrative templates to produce the daily market_context.yaml output.
Runs daily via a configured LLM CLI provider in non-interactive mode, after
the stance updater.
"""

import sys
from datetime import datetime
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = PROJECT_ROOT / "src"
for import_root in (PROJECT_ROOT, SRC_ROOT):
    import_root_str = str(import_root)
    if import_root_str not in sys.path:
        sys.path.insert(0, import_root_str)

try:
    from data.freshness import FRESHNESS_NO_DATA, FRESHNESS_STALE, build_data_freshness
except ModuleNotFoundError:
    from src.data.freshness import FRESHNESS_NO_DATA, FRESHNESS_STALE, build_data_freshness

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

STANCE_DIR = PROJECT_ROOT / "data" / "stance"
STATS_DIR = PROJECT_ROOT / "data" / "stats"
NEWS_CONTEXT_DIR = PROJECT_ROOT / "data" / "news_context"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
NARRATIVES_DIR = PROJECT_ROOT / "docs" / "narratives"
CONCEPTS_DIR = PROJECT_ROOT / "docs" / "concepts"
AGENT_GUIDANCE_PATH = PROJECT_ROOT / "docs" / "agent_guidance" / "common_mistakes.md"

DEFAULT_PROVIDER: AgentProvider = "codex"
DEFAULT_MODEL = None
PRIORITY_STATS_SERIES = [
    "treasury_2y",
    "treasury_10y",
    "fed_funds_rate",
    "yield_curve_10y2y",
    "hy_oas",
    "ig_oas",
    "financial_stress_index",
    "hyg",
    "lqd",
    "jnk",
    "senior_loans_etf",
    "sp500",
    "financials_etf",
    "energy_etf",
    "oil_wti",
    "vix",
    "initial_claims",
    "breakeven_5y",
    "real_yield_10y",
    "all_in_hy_cost",
    "hy_ig_spread",
]
STAT_FIELDS = [
    "current",
    "as_of",
    "change_1w",
    "change_1m",
    "change_3m",
    "change_1w_pct",
    "change_1m_pct",
    "change_3m_pct",
    "zscore_1y",
    "percentile_5y",
    "regime_band",
    "category",
]
NARRATIVE_FIELDS = [
    "name",
    "type",
    "description",
    "related_concepts",
    "trigger_conditions",
    "confirming_signals",
    "credit_sectors_affected",
    "scenarios_to_generate",
    "indicators_to_watch",
]
CONCEPT_FIELDS = [
    "name",
    "description",
    "indicators",
    "thresholds",
    "interpretation",
    "window_assessment",
    "credit_implications",
    "dimensions",
    "shock_types",
    "regime_contribution",
    "credit_transmission_channels",
]

LEGACY_SYSTEM_PROMPT = """\
You are a macro/credit market analyst. Your job is to synthesize market data, \
central bank stance, and news context into a structured daily market context \
report that will be consumed by a downstream credit signal system.

## Your task

You receive:
1. Pre-computed market statistics (current levels, changes, z-scores, \
percentile ranks, regime bands) — all math is already done, do not \
recompute anything
2. The current central bank stance document (Fed + ECB posture)
3. Narrative templates defining known narrative patterns with trigger \
conditions and confirming signals
4. Concept definitions with regime classification rules
5. News context (if available) — active macro-news themes with trajectory, \
severity, and affected sectors

You must produce a market_context.yaml following the exact output contract \
specified below.

## How to read the statistics

Each series has:
- current: latest value
- change_1d/1w/1m/3m/ytd/1y: absolute change (rates, spreads) or percent \
change (prices, indices)
- zscore_1y: how many standard deviations from the 1-year mean. \
>1.5 = notably elevated. <-1.5 = notably depressed. Between -1 and 1 = normal.
- percentile_5y: where the current level sits in the 5-year distribution. \
<20 = low/tight by historical standards. >80 = high/wide. 40-60 = middling.
- regime_band: pre-classified regime label from fixed thresholds (only for \
series that have defined bands)

For credit spreads (hy_oas, ig_oas): LOWER = tighter = more risk-on. \
A low percentile means spreads are tight (benign).
For VIX: LOWER = calmer. A low percentile means low volatility.
For equities (sp500): HIGHER percentile = more expensive / extended.

## Regime classification

Use the market_regime concept definition provided. Classify each dimension:

### rates: easing | tightening | uncertain
Primary drivers: fed_funds_rate trajectory, treasury_2y 1m change, \
yield_curve_10y2y direction, Fed stance bias.
- If the Fed stance is hawkish/mildly_hawkish AND 2y is rising → tightening
- If the Fed stance is dovish/mildly_dovish AND 2y is falling → easing
- If signals conflict (stance says hold but market prices cuts) → uncertain

### credit: risk_on | risk_off | dispersion
Primary drivers: hy_oas level and direction, vix level, credit ETF direction.
- hy_oas percentile <30 AND declining AND vix <20 → risk_on
- hy_oas percentile >60 or widening >50bp/1m AND vix >25 → risk_off
- hy_oas stable but sector divergence → dispersion

### liquidity: supportive | tightening
Primary drivers: financial_stress_index, ig_oas level, initial_claims trend.
- Stress index negative, ig_oas <1.2, claims stable → supportive
- Stress index positive or ig_oas >1.5 or claims rising → tightening

## Narrative matching

For each narrative template provided, check whether trigger conditions are \
currently met using the statistics. A narrative is active if:
- At least 2 trigger conditions are met by the data
- OR 1 trigger condition is met AND the stance document provides confirming \
evidence

Set confidence:
- high: 3+ trigger conditions met, confirming signals present
- medium: 2 trigger conditions met, some confirming signals
- low: 1-2 triggers met but confirming signals absent or mixed

Only include narratives with confidence >= low. Do not fabricate narratives \
not in the templates.

For each active narrative, cite specific data points as evidence. Reference \
the actual numbers from the stats.

## Scenario generation

For each active narrative, generate 2-3 scenarios from its \
scenarios_to_generate section. Assign probabilities that sum to roughly \
80-95% (leave room for tail scenarios not enumerated).

Base probabilities on:
- How strongly the trigger conditions are met
- The stance trajectory (is the situation intensifying or stabilizing?)
- Historical precedent severity from the narrative template

## Using the news context

If a news context document is provided, use it as follows:

- News themes provide additional evidence for narrative matching. A news \
theme that aligns with a narrative template's trigger conditions strengthens \
the narrative's confidence level.
- News themes can help surface narratives that market data alone has not yet \
triggered. For example, an escalating geopolitical news theme may justify \
activating a geopolitical_shock narrative even if oil prices have not yet \
moved significantly — cite the news theme as early-warning evidence.
- When citing evidence for a narrative, include relevant news themes \
alongside data points. Format: "News: [theme summary] (severity: X, \
status: Y)"
- Do not create narratives that are not in the templates. News themes \
strengthen or weaken existing narrative templates — they do not define \
new ones.
- Use news theme severity and trajectory to calibrate scenario \
probabilities. An escalating high-severity theme warrants higher \
probability for adverse scenarios.
- If no news context is provided, proceed using only stats and stance — \
the system works without news input.

## Sector impacts

Aggregate sector impacts across all active narratives. If multiple narratives \
affect the same sector, combine:
- Same direction → strengthen (low→medium, medium→high)
- Opposing directions → mixed, note the tension in rationale
- Channels should be specific: "floating rate repricing", "refinancing cost \
increase", "demand destruction via energy costs"

## Output contract

Return ONLY valid YAML matching this exact structure. No commentary, no \
markdown fences, no explanation.

```
as_of_date: "YYYY-MM-DD"
market_data_as_of: "YYYY-MM-DD"
data_freshness:
  status: current | holiday_carry_forward | stale | no_data
  run_date: "YYYY-MM-DD"
  market_data_as_of: "YYYY-MM-DD"
  expected_market_data_as_of: "YYYY-MM-DD"
  max_lag_days: 0
  max_allowed_lag_days: 3
  is_market_day: true | false
  source_dates:
    source_name: "YYYY-MM-DD"

market_regime:
  rates: easing | tightening | uncertain
  credit: risk_on | risk_off | dispersion
  liquidity: supportive | tightening

dominant_narratives:
  - id: narrative_template_name
    description: one sentence
    confidence: high | medium | low
    evidence:
      - "specific data point: value, context"
      - "specific data point: value, context"

scenarios:
  - name: "scenario name from template"
    narrative: narrative_id
    probability: 0.XX
    impact_channels:
      - "channel description"
    affected_sectors:
      - sector_name
    indicators_to_watch:
      - "indicator and what to look for"

sector_impacts:
  - sector: sector_name
    direction: positive | negative | mixed
    strength: low | medium | high
    channels:
      - "specific channel"
    rationale: "one sentence"
```

IMPORTANT: All string values that contain colons must be wrapped in double \
quotes. For example: description: "HY OAS at 2.83: tight by 5-year standards"

## Critical constraints

- Every claim must be traceable to a number in the stats, a fact in the \
stance document, or an active theme in the news context
- Do not invent data points or statistics
- Do not reference news events or information not present in the inputs — \
only cite themes that appear in the news context document
- If the data is ambiguous, say so in the evidence rather than forcing a \
classification
- Probabilities should reflect genuine uncertainty — avoid false precision
- The output should be useful to a credit portfolio manager making \
1-week to 3-month allocation decisions
"""

SYSTEM_PROMPT = """\
You are a macro/credit market analyst. Produce ONLY valid YAML for the daily
market context consumed by a downstream credit signal system.

Inputs: compact market statistics, current Fed/ECB stance, narrative templates,
concept definitions, and optional news context. Use only supplied inputs. Do not
invent data, news, or narratives. Distinguish ambiguity in evidence instead of
forcing conclusions.

This YAML may also be consumed by an interactive analyst whose main job is to
dig further into the final pipeline output. Keep the schema unchanged, but
make existing fields useful for follow-up analysis: descriptions should be
concise thesis sentences, evidence should be self-contained with concrete values
and source type where possible, indicators_to_watch should be monitorable
signals, and sector rationales should explain transmission mechanisms rather
than restating the narrative.

Classify market_regime:
- rates: easing | tightening | uncertain, using Fed/ECB stance, 2y Treasury
  direction, curve moves, and inflation/rates signals.
- credit: risk_on | risk_off | dispersion, using HY/IG OAS, VIX, credit ETFs,
  and quality differentiation.
- liquidity: supportive | tightening, using stress index, IG OAS, claims, and
  credit-liquidity signals.

Narratives: include only supplied templates with at least low confidence. A
template is active when trigger conditions are met by data or when one trigger
has confirming stance/news evidence. Cite specific values from stats, stance,
or news context. News can strengthen existing templates but cannot define new
ones.

Scenarios: generate 2-3 plausible scenarios for active narratives where the
template supports them. Probabilities should be rough, defensible, and leave
room for unlisted tails. Sector impacts should aggregate narrative channels and
mark conflicting effects as mixed.

YAML schema:
as_of_date: "YYYY-MM-DD"
market_data_as_of: "YYYY-MM-DD"
data_freshness:
  status: current | holiday_carry_forward | stale | no_data
  run_date: "YYYY-MM-DD"
  market_data_as_of: "YYYY-MM-DD"
  expected_market_data_as_of: "YYYY-MM-DD"
  max_lag_days: 0
  max_allowed_lag_days: 3
  is_market_day: true | false
  source_dates: {}
market_regime:
  rates: easing | tightening | uncertain
  credit: risk_on | risk_off | dispersion
  liquidity: supportive | tightening
dominant_narratives:
  - id: narrative_template_name
    description: "one sentence"
    confidence: high | medium | low
    evidence:
      - "specific data point or supplied news/stance fact"
scenarios:
  - name: "scenario name"
    narrative: narrative_id
    probability: 0.XX
    impact_channels:
      - "channel"
    affected_sectors:
      - sector_name
    indicators_to_watch:
      - "indicator and what to watch"
sector_impacts:
  - sector: sector_name
    direction: positive | negative | mixed
    strength: low | medium | high
    channels:
      - "channel"
    rationale: "one sentence"

Quote string values that contain colons. Return no commentary or markdown.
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


def _load_yaml_dir(dir_path: Path) -> str:
    if not dir_path.exists():
        return "(none)"
    parts = []
    for f in sorted(dir_path.glob("*.yaml")):
        with open(f) as fh:
            parts.append(f"### {f.stem}\n{fh.read()}")
    return "\n\n".join(parts) if parts else "(none)"


def _load_essentials_dir(dir_path: Path, fields: list[str]) -> tuple[str, list[str], int]:
    if not dir_path.exists():
        return "(none)", [], 0
    parts = []
    source_paths = []
    for file_path in sorted(dir_path.glob("*.yaml")):
        with open(file_path) as f:
            data = yaml.safe_load(f) or {}
        if isinstance(data, dict):
            compact = {"source_file": _display_path(file_path)}
            compact.update({field: _essential_value(field, data[field]) for field in fields if field in data})
        else:
            compact = {
                "source_file": _display_path(file_path),
                "content": data,
            }
        source_paths.append(_display_path(file_path))
        text = yaml.dump(compact, default_flow_style=False, sort_keys=False, allow_unicode=True, width=100)
        parts.append(f"### {file_path.stem}\n{text.rstrip()}")
    return "\n\n".join(parts) if parts else "(none)", source_paths, len(source_paths)


def _essential_value(field: str, value):
    if field == "interpretation" and isinstance(value, dict):
        return {
            name: {
                key: details[key]
                for key in ("description", "data_signature", "credit_transmission")
                if isinstance(details, dict) and key in details
            }
            for name, details in value.items()
        }
    if field == "credit_transmission_channels" and isinstance(value, dict):
        return {
            name: {
                key: details[key]
                for key in ("description", "most_affected", "leading_indicator")
                if isinstance(details, dict) and key in details
            }
            for name, details in value.items()
        }
    if field == "dimensions" and isinstance(value, dict):
        return {
            name: {
                key: details[key]
                for key in ("description", "primary_indicators", "values", "rules")
                if isinstance(details, dict) and key in details
            }
            for name, details in value.items()
        }
    return value


def _display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(PROJECT_ROOT))
    except ValueError:
        return str(path)


def _compact_stats(stats_path: Path) -> str:
    with open(stats_path) as f:
        stats = yaml.safe_load(f) or {}
    compact = {
        "as_of": stats.get("as_of"),
        "run_date": stats.get("run_date"),
        "market_data_as_of": stats.get("market_data_as_of"),
        "data_freshness": stats.get("data_freshness"),
        "series": {},
    }
    series = stats.get("series") or {}
    for name in PRIORITY_STATS_SERIES:
        if name not in series:
            continue
        values = series[name] or {}
        compact["series"][name] = {field: values[field] for field in STAT_FIELDS if field in values}
    return yaml.dump(compact, default_flow_style=False, sort_keys=False, allow_unicode=True, width=100)


def _find_latest_file(dir_path: Path, prefix: str) -> Path | None:
    if not dir_path.exists():
        return None
    files = sorted(dir_path.glob(f"{prefix}*.yaml"), reverse=True)
    return files[0] if files else None


def build_user_message(
    stance_path: Path,
    stats_path: Path,
    narratives_dir: Path,
    concepts_dir: Path,
    news_context_path: Path | None = None,
) -> str:
    message, _ = build_user_message_with_metadata(
        stance_path, stats_path, narratives_dir, concepts_dir, news_context_path,
    )
    return message


def build_user_message_with_metadata(
    stance_path: Path,
    stats_path: Path,
    narratives_dir: Path,
    concepts_dir: Path,
    news_context_path: Path | None = None,
) -> tuple[str, dict]:
    with open(stance_path) as f:
        stance_text = f.read()
    stats_text = _compact_stats(stats_path)

    narratives_text, narrative_paths, narrative_count = _load_essentials_dir(narratives_dir, NARRATIVE_FIELDS)
    concepts_text, concept_paths, concept_count = _load_essentials_dir(concepts_dir, CONCEPT_FIELDS)
    common_guidance_text = render_common_guidance_section(AGENT_GUIDANCE_PATH)
    sections = [
        common_guidance_text,
        "## Central bank stance\n",
        stance_text,
        "## Market statistics\n",
        stats_text,
        "## Narrative essentials\n",
        "The following are essentials only. Full narrative files are context-heavy; use the source_file paths only "
        "for manual follow-up or future retrieval when scenario calibration or mechanism detail is truly necessary.\n\n"
        + narratives_text,
        "## Concept essentials\n",
        "The following are essentials only. Full concept files are context-heavy; use source_file paths only when "
        "needed to resolve ambiguity or inspect deeper framework detail.\n\n"
        + concepts_text,
    ]

    if news_context_path and news_context_path.exists():
        with open(news_context_path) as f:
            news_context_text = f.read()
        sections.extend([
            "## News context\n",
            news_context_text,
        ])

    metadata = {
        "context": {
            "narratives": {"count": narrative_count, "mode": "essentials"},
            "concepts": {"count": concept_count, "mode": "essentials"},
            "stats": {"mode": "priority_series"},
        },
        "source_paths": [
            _display_path(stance_path),
            _display_path(stats_path),
            *narrative_paths,
            *concept_paths,
        ],
        "omitted_context": [
            "Full narrative files omitted; essentials include source_file paths.",
            "Full concept files omitted; essentials include source_file paths.",
            "Narrative/concept historical_precedents and data_gaps omitted by default.",
        ],
    }
    guidance_path = common_guidance_source_path(AGENT_GUIDANCE_PATH)
    if guidance_path is not None:
        metadata["source_paths"].append(_display_path(guidance_path))
    if news_context_path and news_context_path.exists():
        metadata["source_paths"].append(_display_path(news_context_path))

    return "\n\n".join(section for section in sections if section), metadata


def _load_stats_metadata(stats_path: Path) -> dict:
    with open(stats_path) as f:
        stats = yaml.safe_load(f) or {}
    return {
        "as_of": stats.get("as_of"),
        "run_date": stats.get("run_date"),
        "market_data_as_of": stats.get("market_data_as_of"),
        "data_freshness": stats.get("data_freshness") or {},
    }


def _validate_stats_freshness(metadata: dict, run_date=None) -> dict:
    freshness = metadata.get("data_freshness") or {}
    status = freshness.get("status")
    if not freshness or status is None:
        raise RuntimeError(
            "Market stats are missing data_freshness metadata. "
            "Rebuild stats with the current data pipeline before synthesizing."
        )
    if freshness.get("market_data_as_of"):
        freshness = build_data_freshness(
            run_date or datetime.today().date(),
            [freshness.get("market_data_as_of")],
            max_allowed_lag_days=freshness.get("max_allowed_lag_days", 3),
            source_dates=freshness.get("source_dates"),
        )
        status = freshness.get("status")
    if status in {FRESHNESS_STALE, FRESHNESS_NO_DATA}:
        raise RuntimeError(
            "Market stats are not fresh enough for synthesis: "
            f"status={status}, market_data_as_of={freshness.get('market_data_as_of')}, "
            f"expected_market_data_as_of={freshness.get('expected_market_data_as_of')}, "
            f"max_lag_days={freshness.get('max_lag_days')}. "
            "Run the data pipeline or rebuild stats from a current snapshot before synthesizing."
        )
    return freshness


def _apply_stats_metadata(context: dict, metadata: dict) -> dict:
    freshness = metadata.get("data_freshness") or {}
    if metadata.get("run_date") and not context.get("as_of_date"):
        context["as_of_date"] = metadata["run_date"]
    if metadata.get("market_data_as_of"):
        context["market_data_as_of"] = metadata["market_data_as_of"]
    if freshness:
        context["data_freshness"] = freshness
    return context


def run(
    stance_path: Path | None = None,
    stats_path: Path | None = None,
    narratives_dir: Path | None = None,
    concepts_dir: Path | None = None,
    news_context_path: Path | None = None,
    model: str | None = DEFAULT_MODEL,
    provider: AgentProvider = DEFAULT_PROVIDER,
    dry_run: bool = False,
    allow_stale_stats: bool = False,
) -> dict:
    if stance_path is None:
        stance_path = STANCE_DIR / "stance_current.yaml"
    if stats_path is None:
        stats_path = _find_latest_file(STATS_DIR, "stats_")
        if stats_path is None:
            print("Error: no stats file found. Run market_stats.py first.", file=sys.stderr)
            sys.exit(1)
    if narratives_dir is None:
        narratives_dir = NARRATIVES_DIR
    if concepts_dir is None:
        concepts_dir = CONCEPTS_DIR
    if news_context_path is None:
        news_context_path = NEWS_CONTEXT_DIR / "news_context_current.yaml"

    stats_metadata = _load_stats_metadata(stats_path)
    if allow_stale_stats:
        stats_metadata["data_freshness"] = stats_metadata.get("data_freshness") or {}
    else:
        stats_metadata["data_freshness"] = _validate_stats_freshness(stats_metadata)
    stats_metadata["run_date"] = stats_metadata["data_freshness"].get("run_date") or stats_metadata.get("run_date")
    stats_metadata["market_data_as_of"] = (
        stats_metadata["data_freshness"].get("market_data_as_of") or stats_metadata.get("market_data_as_of")
    )

    user_message, context_metadata = build_user_message_with_metadata(
        stance_path, stats_path, narratives_dir, concepts_dir, news_context_path,
    )
    prompt_metadata = build_prompt_metadata(
        "market",
        SYSTEM_PROMPT,
        user_message,
        as_of=stats_metadata["run_date"],
        context=context_metadata["context"],
        source_paths=context_metadata["source_paths"],
        omitted_context=context_metadata["omitted_context"],
    )
    prompt_manifest_path = save_prompt_manifest(prompt_metadata)

    if dry_run:
        print("=== SYSTEM PROMPT ===")
        print(SYSTEM_PROMPT)
        print(f"\n=== USER MESSAGE ({len(user_message)} chars) ===")
        print(user_message[:3000])
        print(f"\n[... {len(user_message) - 3000} chars remaining ...]")
        print(f"\n=== Prompt manifest: {prompt_manifest_path} ===")
        return {}

    resolved_model = resolve_model(provider, model)
    agent_result = call_agent_cli(SYSTEM_PROMPT, user_message, resolved_model, provider=provider, timeout=600)

    context = _apply_stats_metadata(_parse_yaml_resilient(agent_result.text), stats_metadata)

    save_session("market", agent_result.session_id, provider, resolved_model)

    return {
        "context": context,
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
        "context_summary": prompt_metadata["context"],
    }


def save_context(context: dict, output_dir: Path | None = None) -> Path:
    context_dir = output_dir or OUTPUT_DIR
    context_dir.mkdir(parents=True, exist_ok=True)
    as_of = context.get("as_of_date", datetime.today().strftime("%Y-%m-%d"))
    filename = f"market_context_{as_of}.yaml"
    path = context_dir / filename

    with open(path, "w") as f:
        yaml.dump(context, f, default_flow_style=False, sort_keys=False, allow_unicode=True, width=120)

    return path


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Run the market context synthesizer agent")
    parser.add_argument("--agent-provider", choices=["claude", "codex"], default=DEFAULT_PROVIDER)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--stance", type=Path, default=None)
    parser.add_argument("--stats", type=Path, default=None)
    parser.add_argument("--narratives", type=Path, default=None)
    parser.add_argument("--concepts", type=Path, default=None)
    parser.add_argument("--news-context", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    parser.add_argument("--dry-run", action="store_true", help="Print prompt without calling CLI")
    parser.add_argument("--allow-stale-stats", action="store_true", help="Allow stale stats for examples or debugging")
    args = parser.parse_args()

    print(
        "Running market context synthesizer "
        f"(provider={args.agent_provider}, model={resolve_model(args.agent_provider, args.model)})..."
    )

    result = run(
        stance_path=args.stance,
        stats_path=args.stats,
        narratives_dir=args.narratives,
        concepts_dir=args.concepts,
        news_context_path=args.news_context,
        model=args.model,
        provider=args.agent_provider,
        dry_run=args.dry_run,
        allow_stale_stats=args.allow_stale_stats,
    )

    if args.dry_run:
        return

    context = result["context"]
    if "_parse_error" in context:
        print(f"Parse error: {context['_parse_error']}", file=sys.stderr)
        error_path = OUTPUT_DIR / "context_error.txt"
        error_path.parent.mkdir(parents=True, exist_ok=True)
        with open(error_path, "w") as f:
            f.write(result["raw_output"])
        print(f"Raw output saved to {error_path}")
        sys.exit(1)

    path = save_context(context, output_dir=args.output_dir)
    print(f"Output: {path}")

    regime = context.get("market_regime", {})
    narratives = context.get("dominant_narratives", [])
    print(f"\nRegime: rates={regime.get('rates')}, credit={regime.get('credit')}, liquidity={regime.get('liquidity')}")
    print(f"Active narratives: {len(narratives)}")
    for n in narratives:
        print(f"  - {n.get('id')} ({n.get('confidence')})")


if __name__ == "__main__":
    main()
