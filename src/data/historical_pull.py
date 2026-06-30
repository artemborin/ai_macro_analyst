"""Pull historical FRED data for narrative pattern extraction."""

import os
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

import pandas as pd
from fredapi import Fred

SERIES = {
    "DGS2": "treasury_2y",
    "DGS10": "treasury_10y",
    "T10Y2Y": "yield_curve_10y2y",
    "T10Y3M": "yield_curve_10y3m",
    "DFF": "fed_funds_rate",
    "BAMLH0A0HYM2": "hy_oas",
    "BAMLC0A0CM": "ig_oas",
    "T5YIE": "breakeven_5y",
    "T10YIE": "breakeven_10y",
    "ICSA": "initial_claims",
    "STLFSI4": "financial_stress_index",
    "DCOILWTICO": "oil_wti",
    "VIXCLS": "vix",
    "DTWEXBGS": "dxy_broad",
    "DEXUSEU": "eurusd",
    "CPIAUCSL": "cpi",
    "M2SL": "m2_money_supply",
}

START = "2018-01-01"
END = datetime.today().strftime("%Y-%m-%d")
OUTPUT = "data/historical_fred_2018_2026.csv"


def main():
    api_key = os.environ.get("FRED_API_KEY")
    if not api_key:
        print("Error: FRED_API_KEY not set.", file=sys.stderr)
        sys.exit(1)

    fred = Fred(api_key=api_key)
    frames = {}

    for series_id, name in SERIES.items():
        try:
            data = fred.get_series(series_id, observation_start=START, observation_end=END)
            frames[name] = data
            print(f"  {name}: {len(data)} observations")
        except Exception as e:
            print(f"  {name}: FAILED - {e}")

    df = pd.DataFrame(frames)
    df.index.name = "date"

    os.makedirs("data", exist_ok=True)
    df.to_csv(OUTPUT)
    print(f"\nSaved to {OUTPUT} ({len(df)} rows, {len(df.columns)} columns)")


if __name__ == "__main__":
    main()
