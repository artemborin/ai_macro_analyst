"""Pull historical Yahoo Finance data for all configured tickers."""

import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pandas as pd
import yfinance as yf

from data.config import YFINANCE_TICKERS

START = "2018-01-01"
END = datetime.today().strftime("%Y-%m-%d")
OUTPUT = Path(__file__).resolve().parents[2] / "data" / "historical_yfinance_2018_2026.csv"


def main():
    tickers = list(YFINANCE_TICKERS.keys())
    print(f"Downloading {len(tickers)} tickers from {START} to {END}...")

    raw = yf.download(tickers, start=START, end=END, group_by="ticker", auto_adjust=True)

    frames = {}
    for ticker, name in YFINANCE_TICKERS.items():
        try:
            if len(tickers) == 1:
                series = raw["Close"]
            else:
                series = raw[(ticker, "Close")]
            series = series.dropna()
            frames[name] = series
            print(f"  {name}: {len(series)} observations")
        except Exception as e:
            print(f"  {name}: FAILED - {e}")

    df = pd.DataFrame(frames)
    df.index.name = "date"

    os.makedirs(OUTPUT.parent, exist_ok=True)
    df.to_csv(OUTPUT)
    print(f"\nSaved to {OUTPUT} ({len(df)} rows, {len(df.columns)} columns)")


if __name__ == "__main__":
    main()
