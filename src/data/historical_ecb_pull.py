"""Pull historical ECB CISS (systemic stress) data via the ECB SDW API."""

import os
import sys
from datetime import datetime
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.config import ECB_CISS_SERIES

BASE_URL = "https://data-api.ecb.europa.eu/service/data/CISS"
START = "2018-01-01"
END = datetime.today().strftime("%Y-%m-%d")
OUTPUT = Path(__file__).resolve().parents[2] / "data" / "historical_ecb_2018_2026.csv"


def fetch_series(series_key: str, start: str, end: str) -> pd.Series:
    url = f"{BASE_URL}/{series_key}"
    params = {"startPeriod": start, "endPeriod": end}
    headers = {"Accept": "text/csv"}

    resp = requests.get(url, params=params, headers=headers, timeout=30)
    resp.raise_for_status()

    df = pd.read_csv(StringIO(resp.text))
    df["TIME_PERIOD"] = pd.to_datetime(df["TIME_PERIOD"])
    df = df.set_index("TIME_PERIOD")["OBS_VALUE"].sort_index()
    df.index.name = "date"
    return df


def main():
    print(f"Fetching ECB CISS data from {START} to {END}...")

    frames = {}
    for series_key, name in ECB_CISS_SERIES.items():
        try:
            data = fetch_series(series_key, START, END)
            frames[name] = data
            print(f"  {name}: {len(data)} observations")
        except Exception as e:
            print(f"  {name}: FAILED - {e}")

    df = pd.DataFrame(frames)
    df.index.name = "date"

    os.makedirs(OUTPUT.parent, exist_ok=True)
    df.to_csv(OUTPUT)
    print(f"\nSaved to {OUTPUT} ({len(df)} rows, {len(df.columns)} columns)")


if __name__ == "__main__":
    main()
