"""Daily pipeline orchestrator.

Runs the full sequence:
  1. Market snapshot  (FRED + yfinance + ECB CISS)
  2. RSS pull         (Fed + ECB speeches/statements)
  3. News digest      (Google News RSS fetch + classification)
  4. Market stats     (z-scores, percentiles, regime bands)
  5. Stance updater   (LLM CLI agent — updates central bank stance)
  6. News context     (LLM CLI agent — updates news context)
  7. Market context   (LLM CLI agent — synthesizes final output)

Steps 1-4 are pure data. Steps 5-7 call the configured LLM CLI provider.
Use --data-only to skip the agent steps.
"""

import argparse
import sys
import traceback
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SRC_ROOT = PROJECT_ROOT / "src"
for import_root in (PROJECT_ROOT, SRC_ROOT):
    import_root_str = str(import_root)
    if import_root_str not in sys.path:
        sys.path.insert(0, import_root_str)


def run_snapshot() -> bool:
    from data.snapshot import build_snapshot, save_snapshot

    try:
        snapshot = build_snapshot()
        path = save_snapshot(snapshot)
        print(f"  Snapshot saved to {path}")
        return True
    except Exception as e:
        print(f"  Snapshot FAILED: {e}", file=sys.stderr)
        traceback.print_exc()
        return False


def run_rss() -> bool:
    from data.rss_pull import pull_ecb, pull_fed, save_pull

    today = datetime.today().strftime("%Y-%m-%d")
    ok = True

    try:
        fed_data = pull_fed()
        fed_path = save_pull(fed_data, f"fed_{today}.yaml")
        print(f"  Fed RSS: {fed_data['item_count']} items → {fed_path}")
    except Exception as e:
        print(f"  Fed RSS FAILED: {e}", file=sys.stderr)
        traceback.print_exc()
        ok = False

    try:
        ecb_data = pull_ecb()
        ecb_path = save_pull(ecb_data, f"ecb_{today}.yaml")
        print(f"  ECB RSS: {ecb_data['item_count']} items → {ecb_path}")
    except Exception as e:
        print(f"  ECB RSS FAILED: {e}", file=sys.stderr)
        traceback.print_exc()
        ok = False

    return ok


def run_news() -> bool:
    from data.news.pipeline import run_pipeline

    try:
        raw_path, digest_path, digest = run_pipeline()
        print(f"  Digest: {len(digest['top_items'])} items → {digest_path}")
        return True
    except Exception as e:
        print(f"  News digest FAILED: {e}", file=sys.stderr)
        traceback.print_exc()
        return False


def run_stats(
    data_dir: Path | None = None,
    snapshot_path: Path | None = None,
    snapshot_dir: Path | None = None,
    output_dir: Path | None = None,
) -> bool:
    import pandas as pd

    from data.data_manager import DataManager
    from data.market_stats import build_stats, save_stats
    from data.market_stats import find_latest_snapshot

    try:
        if snapshot_path is None and snapshot_dir is not None:
            snapshot_path = find_latest_snapshot(snapshot_dir)
        run_date = None
        if data_dir is not None or snapshot_path is not None:
            run_date = pd.Timestamp.today().normalize()
        stats = build_stats(
            DataManager(data_dir=data_dir),
            run_date=run_date,
            snapshot_path=snapshot_path,
        )
        path = save_stats(stats, output_dir=output_dir)
        print(f"  Stats: {stats['series_count']} series → {path}")
        return True
    except Exception as e:
        print(f"  Stats FAILED: {e}", file=sys.stderr)
        traceback.print_exc()
        return False


def _print_agent_usage(result: dict) -> None:
    prompt_chars = result.get("prompt_chars") or {}
    if prompt_chars:
        print(
            "  Prompt: "
            f"{prompt_chars.get('system', 0):,} system + "
            f"{prompt_chars.get('user', 0):,} user = "
            f"{prompt_chars.get('total', 0):,} chars"
        )
    context_summary = result.get("context_summary") or {}
    if context_summary:
        narratives = context_summary.get("narratives", {})
        concepts = context_summary.get("concepts", {})
        if narratives or concepts:
            print(
                "  Context: "
                f"essentials={narratives.get('count', 0)} narratives, "
                f"{concepts.get('count', 0)} concepts; full files omitted"
            )
    for warning in result.get("prompt_warnings") or []:
        print(f"  Warning: {warning}")
    if result.get("prompt_manifest"):
        print(f"  Prompt manifest: {result['prompt_manifest']}")
    if "input_tokens" in result and "output_tokens" in result:
        print(f"  Tokens: {result['input_tokens']} in, {result['output_tokens']} out")
    elif "input_chars" in result and "output_chars" in result:
        print(f"  Chars: {result['input_chars']} in, {result['output_chars']} out")


def run_stance_updater(
    model: str | None,
    provider: str,
    stance_path: Path | None = None,
    fed_rss_path: Path | None = None,
    ecb_rss_path: Path | None = None,
    output_dir: Path | None = None,
    dry_run: bool = False,
) -> bool:
    from agents.stance_updater import run, save_stance

    try:
        result = run(
            stance_path=stance_path,
            fed_rss_path=fed_rss_path,
            ecb_rss_path=ecb_rss_path,
            model=model,
            provider=provider,
            dry_run=dry_run,
        )
        if dry_run:
            return True
        stance = result["stance"]
        if "_parse_error" in stance:
            print(f"  Stance updater parse error: {stance['_parse_error']}", file=sys.stderr)
            return False
        current_path, archive_path = save_stance(stance, output_dir=output_dir)
        print(f"  Stance updated: {current_path}")
        print(f"  Agent: {result['provider']} ({result['model']})")
        print(f"  Session: {result.get('session_id', 'n/a')}")
        _print_agent_usage(result)
        return True
    except Exception as e:
        print(f"  Stance updater FAILED: {e}", file=sys.stderr)
        traceback.print_exc()
        return False


def run_news_context(
    model: str | None,
    provider: str,
    context_path: Path | None = None,
    digest_path: Path | None = None,
    output_dir: Path | None = None,
    dry_run: bool = False,
) -> bool:
    from agents.news_context import run, save_news_context

    try:
        result = run(
            context_path=context_path,
            digest_path=digest_path,
            model=model,
            provider=provider,
            dry_run=dry_run,
        )
        if dry_run:
            return True
        news_context = result["news_context"]
        if "_parse_error" in news_context:
            print(f"  News context parse error: {news_context['_parse_error']}", file=sys.stderr)
            return False
        current_path, archive_path = save_news_context(news_context, output_dir=output_dir)
        themes = news_context.get("active_themes", [])
        print(f"  News context updated: {current_path}")
        print(f"  Active themes: {len(themes)}")
        print(f"  Agent: {result['provider']} ({result['model']})")
        print(f"  Session: {result.get('session_id', 'n/a')}")
        _print_agent_usage(result)
        return True
    except Exception as e:
        print(f"  News context FAILED: {e}", file=sys.stderr)
        traceback.print_exc()
        return False


def run_market_synthesizer(
    model: str | None,
    provider: str,
    stance_path: Path | None = None,
    stats_path: Path | None = None,
    narratives_dir: Path | None = None,
    concepts_dir: Path | None = None,
    news_context_path: Path | None = None,
    output_dir: Path | None = None,
    dry_run: bool = False,
    allow_stale_stats: bool = False,
) -> bool:
    from agents.market_synthesizer import run, save_context

    try:
        result = run(
            stance_path=stance_path,
            stats_path=stats_path,
            narratives_dir=narratives_dir,
            concepts_dir=concepts_dir,
            news_context_path=news_context_path,
            model=model,
            provider=provider,
            dry_run=dry_run,
            allow_stale_stats=allow_stale_stats,
        )
        if dry_run:
            return True
        context = result["context"]
        if "_parse_error" in context:
            print(f"  Synthesizer parse error: {context['_parse_error']}", file=sys.stderr)
            return False
        path = save_context(context, output_dir=output_dir)
        regime = context.get("market_regime", {})
        narratives = context.get("dominant_narratives", [])
        print(f"  Output: {path}")
        print(f"  Regime: rates={regime.get('rates')}, credit={regime.get('credit')}, liquidity={regime.get('liquidity')}")
        print(f"  Narratives: {', '.join(n.get('id', '?') for n in narratives)}")
        print(f"  Agent: {result['provider']} ({result['model']})")
        print(f"  Session: {result.get('session_id', 'n/a')}")
        _print_agent_usage(result)
        return True
    except Exception as e:
        print(f"  Synthesizer FAILED: {e}", file=sys.stderr)
        traceback.print_exc()
        return False


def main():
    parser = argparse.ArgumentParser(description="Daily macro analysis pipeline")
    parser.add_argument("--data-only", action="store_true", help="Skip agent steps (1-4 only)")
    parser.add_argument("--agents-only", action="store_true", help="Skip data steps (5-7 only)")
    parser.add_argument(
        "--agent-provider",
        choices=["claude", "codex"],
        default="codex",
        help="LLM CLI provider for agent steps",
    )
    parser.add_argument("--model", default=None, help="Model for agent steps; defaults by provider")
    parser.add_argument("--dry-run", action="store_true", help="Build agent prompts without calling CLI")
    parser.add_argument("--allow-stale-stats", action="store_true", help="Allow stale stats for examples or debugging")
    parser.add_argument("--example-root", type=Path, default=None, help="Use examples/pipeline-style fixture paths")
    parser.add_argument("--data-dir", type=Path, default=None, help="Directory containing historical_*.csv inputs")
    parser.add_argument("--snapshot", type=Path, default=None, help="Snapshot YAML to overlay for stats")
    parser.add_argument("--snapshot-dir", type=Path, default=None, help="Directory containing snapshot_*.yaml files")
    parser.add_argument("--stats-dir", type=Path, default=None, help="Directory for stats outputs or lookup")
    parser.add_argument("--stats", type=Path, default=None, help="Stats YAML for synthesizer")
    parser.add_argument("--stance", type=Path, default=None, help="Current stance YAML")
    parser.add_argument("--stance-output-dir", type=Path, default=None, help="Directory for stance updater outputs")
    parser.add_argument("--fed-rss", type=Path, default=None, help="Fed RSS YAML for stance updater")
    parser.add_argument("--ecb-rss", type=Path, default=None, help="ECB RSS YAML for stance updater")
    parser.add_argument("--news-context", type=Path, default=None, help="News context YAML")
    parser.add_argument("--news-context-output-dir", type=Path, default=None, help="Directory for news context outputs")
    parser.add_argument("--news-digest", type=Path, default=None, help="News digest YAML for news context updater")
    parser.add_argument("--narratives", type=Path, default=None, help="Narrative template directory")
    parser.add_argument("--concepts", type=Path, default=None, help="Concept definition directory")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory for market context outputs")
    args = parser.parse_args()

    if args.example_root is not None:
        root = args.example_root
        args.data_dir = args.data_dir or root / "historical"
        args.snapshot_dir = args.snapshot_dir or root / "snapshots"
        args.stats_dir = args.stats_dir or root / "stats"
        args.stats = args.stats or _latest_fixture(root / "stats", "stats_")
        args.stance = args.stance or root / "stance" / "stance_current.yaml"
        args.stance_output_dir = args.stance_output_dir or root / "generated" / "stance"
        args.fed_rss = args.fed_rss or root / "rss" / "fed_latest.yaml"
        args.ecb_rss = args.ecb_rss or root / "rss" / "ecb_latest.yaml"
        args.news_context = args.news_context or root / "news_context" / "news_context_current.yaml"
        args.news_context_output_dir = args.news_context_output_dir or root / "generated" / "news_context"
        args.news_digest = args.news_digest or root / "news" / "digests" / "macro_news_digest_latest.yaml"
        args.narratives = args.narratives or root / "docs" / "narratives"
        args.concepts = args.concepts or root / "docs" / "concepts"
        args.output_dir = args.output_dir or root / "generated" / "output"
        if args.dry_run:
            args.allow_stale_stats = True

    today = datetime.today().strftime("%Y-%m-%d")
    print(f"=== Daily pipeline: {today} ===\n")

    steps = []
    if not args.agents_only:
        steps.extend([
            ("1. Market snapshot", lambda: run_snapshot()),
            ("2. RSS pull", lambda: run_rss()),
            ("3. News digest", lambda: run_news()),
            (
                "4. Market stats",
                lambda: run_stats(
                    data_dir=args.data_dir,
                    snapshot_path=args.snapshot,
                    snapshot_dir=args.snapshot_dir,
                    output_dir=args.stats_dir,
                ),
            ),
        ])
    if not args.data_only:
        steps.extend([
            (
                "5. Stance updater",
                lambda: run_stance_updater(
                    args.model,
                    args.agent_provider,
                    stance_path=args.stance,
                    fed_rss_path=args.fed_rss,
                    ecb_rss_path=args.ecb_rss,
                    output_dir=args.stance_output_dir,
                    dry_run=args.dry_run,
                ),
            ),
            (
                "6. News context",
                lambda: run_news_context(
                    args.model,
                    args.agent_provider,
                    context_path=args.news_context,
                    digest_path=args.news_digest,
                    output_dir=args.news_context_output_dir,
                    dry_run=args.dry_run,
                ),
            ),
            (
                "7. Market context",
                lambda: run_market_synthesizer(
                    args.model,
                    args.agent_provider,
                    stance_path=args.stance,
                    stats_path=args.stats,
                    narratives_dir=args.narratives,
                    concepts_dir=args.concepts,
                    news_context_path=args.news_context,
                    output_dir=args.output_dir,
                    dry_run=args.dry_run,
                    allow_stale_stats=args.allow_stale_stats,
                ),
            ),
        ])

    results = {}
    for name, fn in steps:
        print(f"{name}...")
        results[name] = fn()
        print()

    print("=== Summary ===")
    for name, ok in results.items():
        status = "OK" if ok else "FAILED"
        print(f"  {name}: {status}")

    all_ok = all(results.values())
    if all_ok:
        print("\nPipeline complete.")
    else:
        print("\nSome steps failed. Check errors above.", file=sys.stderr)

    return 0 if all_ok else 1


def _latest_fixture(dir_path: Path, prefix: str) -> Path | None:
    if not dir_path.exists():
        return None
    files = sorted(dir_path.glob(f"{prefix}*.yaml"), reverse=True)
    return files[0] if files else None


if __name__ == "__main__":
    sys.exit(main())
