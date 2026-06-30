"""Command line interface for macro news ingestion and rule maintenance."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

import yaml

from src.data.news.pipeline import (
    DEFAULT_FEEDS_PATH,
    DEFAULT_NEWS_DIR,
    DEFAULT_RULES_PATH,
    digest_from_raw,
    fetch_to_file,
    run_pipeline,
)
from src.data.news.rules import (
    NewsRule,
    add_rule,
    delete_rule,
    get_rule,
    list_rule_dicts,
    set_rule_enabled,
    update_rule,
    validate_rules,
)


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (KeyError, ValueError, RuntimeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Macro-relevant RSS news ingestion")
    subparsers = parser.add_subparsers(required=True)

    run = subparsers.add_parser("run", help="fetch RSS news and write raw + digest artifacts")
    _add_pipeline_args(run)
    run.set_defaults(func=_run_pipeline)

    fetch = subparsers.add_parser("fetch", help="fetch RSS news and write raw artifact only")
    fetch.add_argument("--feeds-path", type=Path, default=DEFAULT_FEEDS_PATH)
    fetch.add_argument("--output-dir", type=Path, default=DEFAULT_NEWS_DIR)
    fetch.add_argument("--lookback-hours", type=int, default=48)
    fetch.set_defaults(func=_fetch)

    digest = subparsers.add_parser("digest", help="classify an existing raw artifact and write a digest")
    digest.add_argument("--raw-path", type=Path)
    digest.add_argument("--date")
    digest.add_argument("--rules-path", type=Path, default=DEFAULT_RULES_PATH)
    digest.add_argument("--output-dir", type=Path, default=DEFAULT_NEWS_DIR)
    digest.add_argument("--lookback-hours", type=int, default=48)
    digest.add_argument("--max-items", type=int, default=12)
    digest.add_argument("--min-score", type=int, default=5)
    digest.set_defaults(func=_digest)

    rules = subparsers.add_parser("rules", help="manage YAML classification rules")
    rules_sub = rules.add_subparsers(required=True)

    list_cmd = rules_sub.add_parser("list", help="list rules")
    list_cmd.add_argument("--rules-path", type=Path, default=DEFAULT_RULES_PATH)
    list_cmd.set_defaults(func=_rules_list)

    show_cmd = rules_sub.add_parser("show", help="show a rule")
    show_cmd.add_argument("rule_id")
    show_cmd.add_argument("--rules-path", type=Path, default=DEFAULT_RULES_PATH)
    show_cmd.set_defaults(func=_rules_show)

    add_cmd = rules_sub.add_parser("add", help="add a rule")
    _add_rule_edit_args(add_cmd, include_id=True)
    add_cmd.set_defaults(func=_rules_add)

    update_cmd = rules_sub.add_parser("update", help="update a rule")
    update_cmd.add_argument("rule_id")
    _add_rule_edit_args(update_cmd, include_id=False, required=False)
    update_cmd.set_defaults(func=_rules_update)

    enable_cmd = rules_sub.add_parser("enable", help="enable a rule")
    enable_cmd.add_argument("rule_id")
    enable_cmd.add_argument("--rules-path", type=Path, default=DEFAULT_RULES_PATH)
    enable_cmd.set_defaults(func=lambda args: _rules_set_enabled(args, True))

    disable_cmd = rules_sub.add_parser("disable", help="disable a rule")
    disable_cmd.add_argument("rule_id")
    disable_cmd.add_argument("--rules-path", type=Path, default=DEFAULT_RULES_PATH)
    disable_cmd.set_defaults(func=lambda args: _rules_set_enabled(args, False))

    delete_cmd = rules_sub.add_parser("delete", help="delete a rule")
    delete_cmd.add_argument("rule_id")
    delete_cmd.add_argument("--rules-path", type=Path, default=DEFAULT_RULES_PATH)
    delete_cmd.set_defaults(func=_rules_delete)

    validate_cmd = rules_sub.add_parser("validate", help="validate rules YAML")
    validate_cmd.add_argument("--rules-path", type=Path, default=DEFAULT_RULES_PATH)
    validate_cmd.set_defaults(func=_rules_validate)

    return parser


def _add_pipeline_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--feeds-path", type=Path, default=DEFAULT_FEEDS_PATH)
    parser.add_argument("--rules-path", type=Path, default=DEFAULT_RULES_PATH)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_NEWS_DIR)
    parser.add_argument("--lookback-hours", type=int, default=48)
    parser.add_argument("--max-items", type=int, default=12)
    parser.add_argument("--min-score", type=int, default=5)


def _add_rule_edit_args(parser: argparse.ArgumentParser, include_id: bool, required: bool = True) -> None:
    parser.add_argument("--rules-path", type=Path, default=DEFAULT_RULES_PATH)
    if include_id:
        parser.add_argument("--id", required=True)
    parser.add_argument("--topic", required=required)
    parser.add_argument("--priority", type=int, required=required)
    parser.add_argument("--include-term", action="append", dest="include_terms", required=required)
    parser.add_argument("--exclude-term", action="append", dest="exclude_terms", default=None)
    parser.add_argument("--impact-channel", action="append", dest="impact_channels", required=required)
    parser.add_argument("--affected-sector", action="append", dest="affected_sectors", required=required)
    parser.add_argument("--rationale", required=required)
    parser.add_argument("--enabled", action=argparse.BooleanOptionalAction, default=None)


def _run_pipeline(args: argparse.Namespace) -> int:
    raw_path, digest_path, digest = run_pipeline(
        feeds_path=args.feeds_path,
        rules_path=args.rules_path,
        output_dir=args.output_dir,
        lookback_hours=args.lookback_hours,
        max_items=args.max_items,
        min_score=args.min_score,
    )
    print(f"Raw items saved to {raw_path}")
    print(f"Digest saved to {digest_path}")
    print(f"Digest items: {len(digest['top_items'])}")
    return 0


def _fetch(args: argparse.Namespace) -> int:
    raw_path, items, dropped = fetch_to_file(
        feeds_path=args.feeds_path,
        output_dir=args.output_dir,
        lookback_hours=args.lookback_hours,
    )
    print(f"Raw items saved to {raw_path}")
    print(f"Fetched items: {len(items)}")
    if dropped:
        print(f"Dropped counts: {dropped}")
    return 0


def _digest(args: argparse.Namespace) -> int:
    raw_path = args.raw_path
    if raw_path is None:
        if args.date is None:
            raise ValueError("provide --raw-path or --date")
        raw_path = args.output_dir / "raw" / f"news_items_{args.date}.jsonl"

    digest_path, digest = digest_from_raw(
        raw_path=raw_path,
        rules_path=args.rules_path,
        output_dir=args.output_dir,
        date=args.date,
        lookback_hours=args.lookback_hours,
        max_items=args.max_items,
        min_score=args.min_score,
    )
    print(f"Digest saved to {digest_path}")
    print(f"Digest items: {len(digest['top_items'])}")
    return 0


def _rules_list(args: argparse.Namespace) -> int:
    rules = list_rule_dicts(args.rules_path)
    for rule in rules:
        status = "enabled" if rule["enabled"] else "disabled"
        print(f"{rule['id']}\t{status}\tpriority={rule['priority']}\ttopic={rule['topic']}")
    return 0


def _rules_show(args: argparse.Namespace) -> int:
    print(yaml.safe_dump(get_rule(args.rules_path, args.rule_id), sort_keys=False, allow_unicode=True))
    return 0


def _rules_add(args: argparse.Namespace) -> int:
    add_rule(
        args.rules_path,
        NewsRule(
            id=args.id,
            enabled=True if args.enabled is None else args.enabled,
            topic=args.topic,
            priority=args.priority,
            include_terms=args.include_terms,
            exclude_terms=args.exclude_terms or [],
            impact_channels=args.impact_channels,
            affected_sectors=args.affected_sectors,
            rationale=args.rationale,
        ),
    )
    print(f"Added rule {args.id}")
    return 0


def _rules_update(args: argparse.Namespace) -> int:
    updates: dict[str, Any] = {
        "enabled": args.enabled,
        "topic": args.topic,
        "priority": args.priority,
        "include_terms": args.include_terms,
        "exclude_terms": args.exclude_terms,
        "impact_channels": args.impact_channels,
        "affected_sectors": args.affected_sectors,
        "rationale": args.rationale,
    }
    update_rule(args.rules_path, args.rule_id, updates)
    print(f"Updated rule {args.rule_id}")
    return 0


def _rules_set_enabled(args: argparse.Namespace, enabled: bool) -> int:
    set_rule_enabled(args.rules_path, args.rule_id, enabled)
    print(f"{'Enabled' if enabled else 'Disabled'} rule {args.rule_id}")
    return 0


def _rules_delete(args: argparse.Namespace) -> int:
    delete_rule(args.rules_path, args.rule_id)
    print(f"Deleted rule {args.rule_id}")
    return 0


def _rules_validate(args: argparse.Namespace) -> int:
    errors = validate_rules(args.rules_path)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    print(f"Rules valid: {args.rules_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
