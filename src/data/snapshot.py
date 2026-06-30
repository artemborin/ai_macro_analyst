"""Daily market data snapshot: pulls from FRED and yfinance, writes YAML."""

import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import pandas as pd
import requests
import yaml
import yfinance as yf
from fredapi import Fred

from src.data.config import DELTA_WINDOWS, ECB_CISS_SERIES, FRED_SERIES, YFINANCE_TICKERS

SNAPSHOTS_DIR = Path(__file__).resolve().parents[2] / "data" / "snapshots"


def get_fred_data(api_key: str, lookback_days: int = 60) -> dict:
    fred = Fred(api_key=api_key)
    end = datetime.today()
    start = end - timedelta(days=lookback_days)

    results = {}
    for series_id, name in FRED_SERIES.items():
        try:
            data = fred.get_series(series_id, observation_start=start, observation_end=end)
            data = data.dropna()
            if data.empty:
                results[name] = {"current": None, "error": "no data"}
                continue

            current = float(data.iloc[-1])
            entry = {"current": round(current, 4), "as_of": str(data.index[-1].date())}

            for label, days in DELTA_WINDOWS.items():
                if len(data) > days:
                    prev = float(data.iloc[-(days + 1)])
                    entry[f"change_{label}"] = round(current - prev, 4)

            results[name] = entry
        except Exception as e:
            results[name] = {"current": None, "error": str(e)}

    return results


def get_yfinance_data(lookback_days: int = 60) -> dict:
    tickers = list(YFINANCE_TICKERS.keys())
    end = datetime.today()
    start = end - timedelta(days=lookback_days)

    raw = yf.download(tickers, start=start, end=end, progress=False)

    if raw.empty:
        return {name: {"current": None, "error": "no data"} for name in YFINANCE_TICKERS.values()}

    close = raw["Close"]
    results = {}

    for ticker, name in YFINANCE_TICKERS.items():
        try:
            if ticker not in close.columns:
                results[name] = {"current": None, "error": "ticker not found"}
                continue

            series = close[ticker].dropna()
            if series.empty:
                results[name] = {"current": None, "error": "no data"}
                continue

            current = float(series.iloc[-1])
            entry = {
                "current": round(current, 4),
                "as_of": str(series.index[-1].date()),
            }

            for label, days in DELTA_WINDOWS.items():
                if len(series) > days:
                    prev = float(series.iloc[-(days + 1)])
                    change_pct = round((current - prev) / prev * 100, 2)
                    entry[f"change_{label}_pct"] = change_pct

            results[name] = entry
        except Exception as e:
            results[name] = {"current": None, "error": str(e)}

    return results


def get_ecb_data(lookback_days: int = 60) -> dict:
    from io import StringIO

    end = datetime.today()
    start = end - timedelta(days=lookback_days)
    start_str = start.strftime("%Y-%m-%d")
    end_str = end.strftime("%Y-%m-%d")

    results = {}
    for series_key, name in ECB_CISS_SERIES.items():
        try:
            url = f"https://data-api.ecb.europa.eu/service/data/CISS/{series_key}"
            resp = requests.get(
                url,
                params={"startPeriod": start_str, "endPeriod": end_str},
                headers={"Accept": "text/csv"},
                timeout=30,
            )
            resp.raise_for_status()

            df = pd.read_csv(StringIO(resp.text))
            df["TIME_PERIOD"] = pd.to_datetime(df["TIME_PERIOD"])
            data = df.set_index("TIME_PERIOD")["OBS_VALUE"].sort_index().dropna()

            if data.empty:
                results[name] = {"current": None, "error": "no data"}
                continue

            current = float(data.iloc[-1])
            entry = {"current": round(current, 6), "as_of": str(data.index[-1].date())}

            for label, days in DELTA_WINDOWS.items():
                if len(data) > days:
                    prev = float(data.iloc[-(days + 1)])
                    entry[f"change_{label}"] = round(current - prev, 6)

            results[name] = entry
        except Exception as e:
            results[name] = {"current": None, "error": str(e)}

    return results


def build_snapshot() -> dict:
    api_key = os.environ.get("FRED_API_KEY")
    if not api_key:
        print("Error: FRED_API_KEY environment variable not set.", file=sys.stderr)
        print("Get a free key at https://fred.stlouisfed.org/docs/api/api_key.html", file=sys.stderr)
        sys.exit(1)

    today = datetime.today().strftime("%Y-%m-%d")
    print(f"Building snapshot for {today}...")

    print("  Fetching FRED data...")
    fred_data = get_fred_data(api_key)

    print("  Fetching yfinance data...")
    yf_data = get_yfinance_data()

    print("  Fetching ECB CISS data...")
    ecb_data = get_ecb_data()

    snapshot = {
        "as_of_date": today,
        "generated_at": datetime.now(UTC).isoformat(),
        "rates": {
            "treasuries": {
                k: fred_data[k]
                for k in ["treasury_2y", "treasury_5y", "treasury_10y", "treasury_30y"]
                if k in fred_data
            },
            "yield_curve": {
                k: fred_data[k]
                for k in ["yield_curve_10y2y", "yield_curve_10y3m"]
                if k in fred_data
            },
            "fed_funds": fred_data.get("fed_funds_rate"),
        },
        "credit": {
            "spreads": {
                k: fred_data[k]
                for k in ["hy_oas", "ig_oas"]
                if k in fred_data
            },
            "etfs": {
                k: yf_data[k]
                for k in ["hyg", "lqd", "jnk", "senior_loans_etf", "em_bonds_etf"]
                if k in yf_data
            },
        },
        "inflation": {
            "breakevens": {
                k: fred_data[k]
                for k in ["breakeven_5y", "breakeven_10y"]
                if k in fred_data
            },
            "tips_etf": yf_data.get("tips_etf"),
        },
        "equities": {
            k: yf_data[k]
            for k in ["sp500", "spy", "financials_etf", "energy_etf"]
            if k in yf_data
        },
        "volatility": {
            "vix": yf_data.get("vix"),
        },
        "commodities": {
            k: yf_data[k]
            for k in ["oil_wti", "gold", "copper"]
            if k in yf_data
        },
        "fx": {
            "dxy": yf_data.get("dxy"),
        },
        "duration_proxies": {
            k: yf_data[k]
            for k in ["tlt_20y_treasury", "shy_1_3y_treasury"]
            if k in yf_data
        },
        "stress": {
            "financial_stress_index": fred_data.get("financial_stress_index"),
        },
        "labor": {
            k: fred_data[k]
            for k in ["initial_claims", "continued_claims"]
            if k in fred_data
        },
        "european_stress": {
            "systemic": ecb_data.get("ciss_systemic_stress"),
            "financial": ecb_data.get("ciss_financial_stress"),
            "bond_market": ecb_data.get("ciss_bond_stress"),
            "equity_market": ecb_data.get("ciss_equity_stress"),
            "cross_correlation": ecb_data.get("ciss_cross_correlation"),
            "sovereign": {
                k: ecb_data[k]
                for k in ["ciss_sovereign_italy", "ciss_sovereign_germany"]
                if k in ecb_data
            },
        },
    }

    return snapshot


def save_snapshot(snapshot: dict) -> Path:
    SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"snapshot_{snapshot['as_of_date']}.yaml"
    path = SNAPSHOTS_DIR / filename

    with open(path, "w") as f:
        yaml.dump(snapshot, f, default_flow_style=False, sort_keys=False, allow_unicode=True)

    return path


def main():
    snapshot = build_snapshot()
    path = save_snapshot(snapshot)
    print(f"Snapshot saved to {path}")


if __name__ == "__main__":
    main()
