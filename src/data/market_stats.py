"""Pre-compute daily market statistics for the LLM synthesis agent.

Reads historical data via DataManager and produces a stats YAML with
current levels, multi-horizon changes, z-scores, percentile ranks,
and regime bands for every tracked series.
"""

import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.data_manager import DataManager, THRESHOLDS, INVERTED_POLARITY
from data.freshness import build_data_freshness

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATS_DIR = PROJECT_ROOT / "data" / "stats"

DELTA_WINDOWS = {
    "1d": 1,
    "1w": 5,
    "1m": 21,
    "3m": 63,
    "ytd": "ytd",
    "1y": 252,
}

ZSCORE_WINDOW = 252
PERCENTILE_WINDOW = 252 * 5
MAX_ALLOWED_MARKET_DATA_LAG_DAYS = 3
CORE_MARKET_SERIES = {
    "treasury_2y",
    "treasury_10y",
    "hy_oas",
    "ig_oas",
    "hyg",
    "lqd",
    "sp500",
    "vix",
}
SNAPSHOT_SERIES_ALIASES = {
    "fed_funds": "fed_funds_rate",
    "systemic": "ciss_systemic_stress",
    "financial": "ciss_financial_stress",
    "bond_market": "ciss_bond_stress",
    "equity_market": "ciss_equity_stress",
    "cross_correlation": "ciss_cross_correlation",
}


def _regime_band(series_name: str, value: float) -> str | None:
    bands = THRESHOLDS.get(series_name)
    if not bands or value is None or np.isnan(value):
        return None
    for band in bands:
        if band["min"] <= value < band["max"]:
            return band["label"].lower()
    return None


def compute_series_stats(dm: DataManager, series_name: str, as_of: pd.Timestamp) -> dict | None:
    if hasattr(dm, "get_observed_series"):
        observed = dm.get_observed_series([series_name])
        df = observed if not observed.empty else dm.get_series([series_name])
    else:
        df = dm.get_series([series_name])
    if df.empty or series_name not in df.columns:
        return None

    s = df[series_name].dropna()
    s = s[s.index <= as_of]
    if s.empty:
        return None

    current = float(s.iloc[-1])
    current_date = s.index[-1]

    stats: dict = {
        "current": round(current, 4),
        "as_of": str(current_date.date()),
    }

    is_rate_like = series_name in INVERTED_POLARITY or any(
        k in series_name for k in ["treasury", "yield_curve", "fed_funds", "breakeven", "oas", "spread"]
    )

    for label, window in DELTA_WINDOWS.items():
        if window == "ytd":
            year_start = pd.Timestamp(f"{as_of.year}-01-01")
            ytd_data = s[s.index >= year_start]
            if len(ytd_data) > 1:
                prev = float(ytd_data.iloc[0])
                if is_rate_like:
                    stats["change_ytd"] = round(current - prev, 4)
                else:
                    if prev != 0:
                        stats["change_ytd_pct"] = round((current - prev) / prev * 100, 2)
            continue

        if len(s) > window:
            prev = float(s.iloc[-(window + 1)])
            if is_rate_like:
                stats[f"change_{label}"] = round(current - prev, 4)
            else:
                if prev != 0:
                    stats[f"change_{label}_pct"] = round((current - prev) / prev * 100, 2)

    if len(s) >= ZSCORE_WINDOW:
        recent = s.iloc[-ZSCORE_WINDOW:]
        mean = float(recent.mean())
        std = float(recent.std())
        if std > 0:
            stats["zscore_1y"] = round((current - mean) / std, 2)

    pct_data = s.iloc[-PERCENTILE_WINDOW:] if len(s) >= PERCENTILE_WINDOW else s
    rank = float((pct_data < current).sum()) / len(pct_data) * 100
    stats["percentile_5y"] = round(rank, 1)

    band = _regime_band(series_name, current)
    if band:
        stats["regime_band"] = band

    return stats


def build_stats(
    dm: DataManager | None = None,
    as_of: pd.Timestamp | None = None,
    run_date: pd.Timestamp | None = None,
    snapshot_path: Path | None = None,
) -> dict:
    if dm is None:
        dm = DataManager()
    source_dates = dm.source_max_dates()
    snapshot_observations, snapshot_stats, snapshot_source_dates = _load_snapshot_observations(
        snapshot_path,
        dm.all_series_names(),
    )
    if snapshot_observations:
        dm = dm.with_observations(snapshot_observations)
        source_dates.update(snapshot_source_dates)
    if as_of is None:
        _, max_date = dm.date_range()
        as_of = max_date
    if run_date is None:
        run_date = pd.Timestamp.today().normalize()

    series_stats = {}
    for category, names in dm.list_series().items():
        for name in names:
            result = compute_series_stats(dm, name, as_of)
            if result:
                if name in snapshot_stats:
                    result.update(snapshot_stats[name])
                result["category"] = category
                series_stats[name] = result

    core_dates = [
        stats["as_of"]
        for name, stats in series_stats.items()
        if name in CORE_MARKET_SERIES and stats.get("as_of")
    ]
    market_dates = core_dates or [stats["as_of"] for stats in series_stats.values() if stats.get("as_of")]
    freshness = build_data_freshness(
        run_date,
        market_dates,
        max_allowed_lag_days=MAX_ALLOWED_MARKET_DATA_LAG_DAYS,
        source_dates=source_dates,
    )

    return {
        "as_of": str(as_of.date()),
        "run_date": str(pd.Timestamp(run_date).date()),
        "market_data_as_of": freshness["market_data_as_of"],
        "data_freshness": freshness,
        "generated_at": datetime.now(UTC).isoformat(),
        "series_count": len(series_stats),
        "series": series_stats,
    }


def _load_snapshot_observations(
    snapshot_path: Path | None,
    known_series: list[str],
) -> tuple[dict[str, tuple[pd.Timestamp, float]], dict[str, dict], dict[str, pd.Timestamp]]:
    path = snapshot_path or _find_latest_snapshot()
    if path is None or not path.exists():
        return {}, {}, {}

    try:
        with open(path) as f:
            snapshot = yaml.safe_load(f) or {}
    except OSError:
        return {}, {}, {}

    known = set(known_series)
    observations: dict[str, tuple[pd.Timestamp, float]] = {}
    snapshot_stats: dict[str, dict] = {}
    dates: list[pd.Timestamp] = []

    def collect(node: object, key: str | None = None) -> None:
        if not isinstance(node, dict):
            return
        if "current" in node and "as_of" in node:
            series_name = SNAPSHOT_SERIES_ALIASES.get(key or "", key)
            if series_name in known and node["current"] is not None:
                try:
                    as_of = pd.Timestamp(node["as_of"]).normalize()
                    observations[series_name] = (as_of, float(node["current"]))
                    snapshot_stats[series_name] = _snapshot_series_stats(node)
                    dates.append(as_of)
                except (TypeError, ValueError):
                    return
            return
        for child_key, child in node.items():
            collect(child, str(child_key))

    collect(snapshot)
    source_dates = {"latest_snapshot": max(dates)} if dates else {}
    return observations, snapshot_stats, source_dates


def _snapshot_series_stats(entry: dict) -> dict:
    stats = {
        "current": round(float(entry["current"]), 4),
        "as_of": str(pd.Timestamp(entry["as_of"]).date()),
    }
    for key, value in entry.items():
        if not key.startswith("change_") or value is None:
            continue
        try:
            stats[key] = round(float(value), 4)
        except (TypeError, ValueError):
            continue
    return stats


def _find_latest_snapshot() -> Path | None:
    snapshots_dir = PROJECT_ROOT / "data" / "snapshots"
    return find_latest_snapshot(snapshots_dir)


def find_latest_snapshot(snapshots_dir: Path) -> Path | None:
    if not snapshots_dir.exists():
        return None
    files = sorted(snapshots_dir.glob("snapshot_*.yaml"), reverse=True)
    return files[0] if files else None


def save_stats(stats: dict, output_dir: Path | None = None) -> Path:
    stats_dir = output_dir or STATS_DIR
    stats_dir.mkdir(parents=True, exist_ok=True)
    filename = f"stats_{stats['as_of']}.yaml"
    path = stats_dir / filename
    with open(path, "w") as f:
        yaml.dump(stats, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
    return path


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Compute market statistics")
    parser.add_argument("--data-dir", type=Path, default=None, help="Directory containing historical_*.csv inputs")
    parser.add_argument("--snapshot", type=Path, default=None, help="Snapshot YAML to overlay onto historical data")
    parser.add_argument("--snapshot-dir", type=Path, default=None, help="Directory to search for latest snapshot_*.yaml")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory for stats_YYYY-MM-DD.yaml output")
    parser.add_argument("--as-of", type=str, default=None, help="As-of date for stats, YYYY-MM-DD")
    parser.add_argument("--run-date", type=str, default=None, help="Run date for freshness checks, YYYY-MM-DD")
    args = parser.parse_args()

    print("Computing market statistics...")
    snapshot_path = args.snapshot
    if snapshot_path is None and args.snapshot_dir is not None:
        snapshot_path = find_latest_snapshot(args.snapshot_dir)
    stats = build_stats(
        DataManager(data_dir=args.data_dir),
        as_of=pd.Timestamp(args.as_of) if args.as_of else None,
        run_date=pd.Timestamp(args.run_date) if args.run_date else None,
        snapshot_path=snapshot_path,
    )
    path = save_stats(stats, output_dir=args.output_dir)
    print(f"Stats for {stats['as_of']}: {stats['series_count']} series saved to {path}")


if __name__ == "__main__":
    main()
