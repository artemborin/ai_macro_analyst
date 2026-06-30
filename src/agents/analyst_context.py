"""Build deterministic context packs for interactive market analyst sessions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import yaml

try:
    from agents.common_guidance import common_guidance_source_path, render_common_guidance_section
except ModuleNotFoundError:
    try:
        from common_guidance import common_guidance_source_path, render_common_guidance_section
    except ModuleNotFoundError:
        from src.agents.common_guidance import common_guidance_source_path, render_common_guidance_section

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_DIR = DATA_DIR / "output"
STATS_DIR = DATA_DIR / "stats"
STANCE_DIR = DATA_DIR / "stance"
NEWS_CONTEXT_DIR = DATA_DIR / "news_context"
NEWS_DIGEST_DIR = DATA_DIR / "news" / "digests"
ANALYST_CONTEXT_DIR = DATA_DIR / "analyst_context"
NARRATIVES_DIR = PROJECT_ROOT / "docs" / "narratives"
CONCEPTS_DIR = PROJECT_ROOT / "docs" / "concepts"
REFERENCE_DIR = PROJECT_ROOT / "docs" / "reference"
AGENT_GUIDANCE_PATH = PROJECT_ROOT / "docs" / "agent_guidance" / "common_mistakes.md"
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


@dataclass(frozen=True)
class ContextSource:
    label: str
    path: Path | None
    required: bool = False


@dataclass(frozen=True)
class AnalystContextPack:
    as_of_date: str
    context_path: Path
    source_paths: list[Path]
    missing_sources: list[str]


class AnalystContextError(RuntimeError):
    """Raised when an analyst context pack cannot be built."""


def build_context_pack(as_of: str | None = None, output_dir: Path = ANALYST_CONTEXT_DIR) -> AnalystContextPack:
    """Build and save an analyst context pack for the requested market context."""
    market_context_path = _select_market_context(as_of)
    market_context = _load_yaml(market_context_path)
    as_of_date = str(market_context.get("as_of_date") or _date_from_name(market_context_path, "market_context_"))

    sources = [
        ContextSource("common_agent_guidance", common_guidance_source_path(AGENT_GUIDANCE_PATH)),
        ContextSource("market_context", market_context_path, required=True),
        ContextSource("market_stats", _find_optional_date_file(STATS_DIR, "stats_", as_of_date)),
        ContextSource("central_bank_stance", _find_stance_file(as_of_date)),
        ContextSource("news_context", _find_news_context_file(as_of_date)),
        ContextSource("news_digest", _find_optional_date_file(NEWS_DIGEST_DIR, "macro_news_digest_", as_of_date)),
        ContextSource("narrative_templates", NARRATIVES_DIR if NARRATIVES_DIR.exists() else None),
        ContextSource("concept_definitions", CONCEPTS_DIR if CONCEPTS_DIR.exists() else None),
        ContextSource("reference_catalog", REFERENCE_DIR / "catalog.yaml" if (REFERENCE_DIR / "catalog.yaml").exists() else None),
    ]

    output_dir.mkdir(parents=True, exist_ok=True)
    context_path = output_dir / f"analyst_context_{as_of_date}.md"
    content = _render_context_pack(as_of_date, sources)
    context_path.write_text(content)

    return AnalystContextPack(
        as_of_date=as_of_date,
        context_path=context_path,
        source_paths=[source.path for source in sources if source.path is not None],
        missing_sources=[source.label for source in sources if source.path is None],
    )


def _select_market_context(as_of: str | None) -> Path:
    if as_of:
        exact = OUTPUT_DIR / f"market_context_{as_of}.yaml"
        if exact.exists():
            return exact
        raise AnalystContextError(
            f"No market context found for {as_of}. Run the daily pipeline or choose an available as-of date."
        )

    latest = _latest_file(OUTPUT_DIR, "market_context_")
    if latest is None:
        raise AnalystContextError(
            "No market context files found. Run `conda run -n macro-analyst python src/data/run_daily.py` first."
        )
    return latest


def _render_context_pack(as_of_date: str, sources: list[ContextSource]) -> str:
    lines = [
        f"# Interactive Market Analyst Context: {as_of_date}",
        "",
        "## Analyst Instructions",
        "",
        "You are an interactive macro and credit market analyst. Help the user understand the current regime, "
        "dominant narratives, scenario uncertainty, sector transmission channels, and evidence quality.",
        "",
        "Ground material claims in the supplied artifacts. Distinguish direct evidence from inference. "
        "Do not make issuer-level trading recommendations. Do not introduce live news, market prices, or "
        "external facts unless the user explicitly asks for a fresh lookup outside this seeded context.",
        "",
    ]
    common_guidance = render_common_guidance_section(AGENT_GUIDANCE_PATH)
    if common_guidance:
        lines.extend([common_guidance, ""])
    lines.extend([
        "## Source Manifest",
        "",
    ])

    for source in sources:
        if source.path is None:
            lines.append(f"- {source.label}: MISSING")
        elif source.path.is_dir():
            files = _yaml_files(source.path)
            lines.append(f"- {source.label}: {source.path.relative_to(PROJECT_ROOT)} ({len(files)} files)")
        else:
            lines.append(f"- {source.label}: {source.path.relative_to(PROJECT_ROOT)}")

    missing = [source.label for source in sources if source.path is None]
    if missing:
        lines.extend(["", "## Missing Sources", ""])
        lines.extend([f"- {label}" for label in missing])

    for source in sources:
        if source.path is None:
            continue
        if source.label == "common_agent_guidance":
            continue
        if source.label == "narrative_templates":
            lines.extend(_render_essentials_directory(source.label, source.path, NARRATIVE_FIELDS))
        elif source.label == "concept_definitions":
            lines.extend(_render_essentials_directory(source.label, source.path, CONCEPT_FIELDS))
        elif source.path.is_dir():
            lines.extend(_render_yaml_directory(source.label, source.path))
        else:
            lines.extend(_render_file(source.label, source.path))

    lines.append("")
    return "\n".join(lines)


def _render_file(label: str, path: Path) -> list[str]:
    return [
        "",
        f"## {label}",
        "",
        f"Source: `{path.relative_to(PROJECT_ROOT)}`",
        "",
        "```yaml",
        path.read_text().strip(),
        "```",
    ]


def _render_yaml_directory(label: str, path: Path) -> list[str]:
    lines = ["", f"## {label}", ""]
    files = _yaml_files(path)
    if not files:
        lines.append("(no YAML files found)")
        return lines
    for file_path in files:
        lines.extend([
            "",
            f"### {file_path.relative_to(PROJECT_ROOT)}",
            "",
            "```yaml",
            file_path.read_text().strip(),
            "```",
        ])
    return lines


def _render_essentials_directory(label: str, path: Path, fields: list[str]) -> list[str]:
    lines = [
        "",
        f"## {label}",
        "",
        "Essentials only. Full files are context-heavy; inspect source_file paths only when deeper detail is necessary.",
    ]
    files = _yaml_files(path)
    if not files:
        lines.append("(no YAML files found)")
        return lines

    for file_path in files:
        data = _load_yaml(file_path)
        compact = {"source_file": str(file_path.relative_to(PROJECT_ROOT))}
        compact.update({field: _essential_value(field, data[field]) for field in fields if field in data})
        lines.extend([
            "",
            f"### {file_path.relative_to(PROJECT_ROOT)}",
            "",
            "```yaml",
            yaml.dump(compact, default_flow_style=False, sort_keys=False, allow_unicode=True, width=100).strip(),
            "```",
        ])
    return lines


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


def _find_stance_file(as_of: str) -> Path | None:
    exact = STANCE_DIR / f"stance_{as_of}.yaml"
    if exact.exists():
        return exact
    current = STANCE_DIR / "stance_current.yaml"
    return current if current.exists() else _find_optional_date_file(STANCE_DIR, "stance_", as_of)


def _find_news_context_file(as_of: str) -> Path | None:
    exact = NEWS_CONTEXT_DIR / f"news_context_{as_of}.yaml"
    if exact.exists():
        return exact
    current = NEWS_CONTEXT_DIR / "news_context_current.yaml"
    return current if current.exists() else _find_optional_date_file(NEWS_CONTEXT_DIR, "news_context_", as_of)


def _find_optional_date_file(directory: Path, prefix: str, as_of: str) -> Path | None:
    exact = directory / f"{prefix}{as_of}.yaml"
    if exact.exists():
        return exact

    candidates = []
    requested = _parse_date(as_of)
    for path in _matching_files(directory, prefix):
        file_date = _parse_date(_date_from_name(path, prefix))
        if file_date and requested and file_date <= requested:
            candidates.append((file_date, path))
    if candidates:
        return sorted(candidates, key=lambda item: item[0], reverse=True)[0][1]
    return _latest_file(directory, prefix)


def _latest_file(directory: Path, prefix: str) -> Path | None:
    files = _matching_files(directory, prefix)
    return files[-1] if files else None


def _matching_files(directory: Path, prefix: str) -> list[Path]:
    if not directory.exists():
        return []
    return sorted(directory.glob(f"{prefix}*.yaml"))


def _yaml_files(directory: Path) -> list[Path]:
    return sorted([*directory.glob("*.yaml"), *directory.glob("*.yml")])


def _date_from_name(path: Path, prefix: str) -> str:
    return path.stem.removeprefix(prefix)


def _parse_date(value: str):
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _load_yaml(path: Path) -> dict:
    with open(path) as f:
        data = yaml.safe_load(f)
    return data if isinstance(data, dict) else {}
