"""Unified data loading for the macro dashboard."""

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRED_CSV = PROJECT_ROOT / "data" / "historical_fred_2018_2026.csv"
YFINANCE_CSV = PROJECT_ROOT / "data" / "historical_yfinance_2018_2026.csv"
ECB_CSV = PROJECT_ROOT / "data" / "historical_ecb_2018_2026.csv"
CONCEPTS_DIR = PROJECT_ROOT / "docs" / "concepts"

SERIES_CATEGORIES = {
    "Rates": [
        "treasury_2y", "treasury_5y", "treasury_10y", "treasury_30y",
        "fed_funds_rate", "yield_curve_10y2y", "yield_curve_10y3m",
    ],
    "Credit": ["hy_oas", "ig_oas", "financial_stress_index"],
    "Credit ETFs": ["hyg", "lqd", "jnk", "senior_loans_etf", "em_bonds_etf"],
    "Equities": ["sp500", "spy", "financials_etf", "energy_etf"],
    "Commodities": ["oil_wti", "gold", "copper"],
    "FX": ["dxy"],
    "Volatility": ["vix"],
    "Inflation": ["breakeven_5y", "breakeven_10y", "tips_etf"],
    "Labor": ["initial_claims", "continued_claims"],
    "European Stress": [
        "ciss_systemic_stress", "ciss_financial_stress",
        "ciss_bond_stress", "ciss_equity_stress", "ciss_cross_correlation",
        "ciss_sovereign_italy", "ciss_sovereign_germany",
    ],
    "Derived": [
        "hy_ig_spread", "all_in_hy_cost", "all_in_ig_cost",
        "real_yield_10y", "forward_5y5y_breakeven", "hyg_lqd_ratio",
        "ciss_sovereign_it_de_spread",
    ],
}

INVERTED_POLARITY = {
    "hy_oas", "ig_oas", "financial_stress_index", "vix", "initial_claims", "continued_claims",
    "ciss_systemic_stress", "ciss_financial_stress", "ciss_bond_stress", "ciss_equity_stress",
    "ciss_sovereign_italy", "ciss_sovereign_germany", "ciss_sovereign_it_de_spread",
}

THRESHOLDS = {
    "hy_oas": [
        {"label": "Benign", "min": 0, "max": 3.5, "color": "rgba(45,139,87,0.12)"},
        {"label": "Normal", "min": 3.5, "max": 4.5, "color": "rgba(212,168,67,0.12)"},
        {"label": "Stressed", "min": 4.5, "max": 6.0, "color": "rgba(199,81,70,0.12)"},
        {"label": "Crisis", "min": 6.0, "max": 25.0, "color": "rgba(199,81,70,0.25)"},
    ],
    "ig_oas": [
        {"label": "Benign", "min": 0, "max": 1.0, "color": "rgba(45,139,87,0.12)"},
        {"label": "Normal", "min": 1.0, "max": 1.3, "color": "rgba(212,168,67,0.12)"},
        {"label": "Stressed", "min": 1.3, "max": 1.8, "color": "rgba(199,81,70,0.12)"},
        {"label": "Crisis", "min": 1.8, "max": 10.0, "color": "rgba(199,81,70,0.25)"},
    ],
    "financial_stress_index": [
        {"label": "Normal", "min": -5.0, "max": 0.0, "color": "rgba(45,139,87,0.12)"},
        {"label": "Elevated", "min": 0.0, "max": 1.0, "color": "rgba(212,168,67,0.12)"},
        {"label": "High", "min": 1.0, "max": 10.0, "color": "rgba(199,81,70,0.25)"},
    ],
    "vix": [
        {"label": "Benign", "min": 0, "max": 15, "color": "rgba(45,139,87,0.12)"},
        {"label": "Normal", "min": 15, "max": 20, "color": "rgba(212,168,67,0.12)"},
        {"label": "Elevated", "min": 20, "max": 30, "color": "rgba(199,81,70,0.12)"},
        {"label": "Crisis", "min": 30, "max": 100, "color": "rgba(199,81,70,0.25)"},
    ],
    "hy_ig_spread": [
        {"label": "Compressed", "min": 0, "max": 2.5, "color": "rgba(199,81,70,0.12)"},
        {"label": "Tight", "min": 2.5, "max": 3.0, "color": "rgba(212,168,67,0.12)"},
        {"label": "Normal", "min": 3.0, "max": 4.0, "color": "rgba(45,139,87,0.12)"},
        {"label": "Wide", "min": 4.0, "max": 5.5, "color": "rgba(212,168,67,0.12)"},
        {"label": "Stressed", "min": 5.5, "max": 8.0, "color": "rgba(199,81,70,0.12)"},
        {"label": "Crisis", "min": 8.0, "max": 25.0, "color": "rgba(199,81,70,0.25)"},
    ],
    "all_in_hy_cost": [
        {"label": "Wide Open", "min": 0, "max": 7.0, "color": "rgba(45,139,87,0.12)"},
        {"label": "Open", "min": 7.0, "max": 9.0, "color": "rgba(212,168,67,0.12)"},
        {"label": "Narrowing", "min": 9.0, "max": 11.0, "color": "rgba(199,81,70,0.12)"},
        {"label": "Closed", "min": 11.0, "max": 30.0, "color": "rgba(199,81,70,0.25)"},
    ],
    "ciss_systemic_stress": [
        {"label": "Calm", "min": 0, "max": 0.15, "color": "rgba(45,139,87,0.12)"},
        {"label": "Elevated", "min": 0.15, "max": 0.35, "color": "rgba(212,168,67,0.12)"},
        {"label": "Stressed", "min": 0.35, "max": 0.60, "color": "rgba(199,81,70,0.12)"},
        {"label": "Crisis", "min": 0.60, "max": 1.0, "color": "rgba(199,81,70,0.25)"},
    ],
}


class DataManager:
    def __init__(
        self,
        fred_csv: Path | None = None,
        yfinance_csv: Path | None = None,
        ecb_csv: Path | None = None,
        data_dir: Path | None = None,
    ):
        if data_dir is not None:
            fred_csv = fred_csv or data_dir / FRED_CSV.name
            yfinance_csv = yfinance_csv or data_dir / YFINANCE_CSV.name
            ecb_csv = ecb_csv or data_dir / ECB_CSV.name

        self._fred = self._load_csv(fred_csv or FRED_CSV)
        self._yfinance = self._load_csv(yfinance_csv or YFINANCE_CSV)
        self._ecb = self._load_csv(ecb_csv or ECB_CSV)
        self._observed = self._merge(ffill=False)
        self._merged = self._observed.ffill()
        self._add_derived()

    def _load_csv(self, path: Path) -> pd.DataFrame:
        if not path.exists():
            return pd.DataFrame()
        df = pd.read_csv(path, index_col=0, parse_dates=True)
        df.index.name = "date"
        return df

    def source_max_dates(self) -> dict[str, pd.Timestamp | None]:
        return {
            "historical_fred": self._fred.index.max() if not self._fred.empty else None,
            "historical_yfinance": self._yfinance.index.max() if not self._yfinance.empty else None,
            "historical_ecb": self._ecb.index.max() if not self._ecb.empty else None,
        }

    def _merge(self, ffill: bool = True) -> pd.DataFrame:
        sources = [self._fred, self._yfinance, self._ecb]
        sources = [s for s in sources if not s.empty]
        if not sources:
            return pd.DataFrame()
        combined = sources[0].copy()
        for src in sources[1:]:
            overlap = combined.columns.intersection(src.columns)
            deduped = src.drop(columns=overlap)
            combined = combined.join(deduped, how="outer")
        if ffill:
            combined = combined.ffill()
        return combined

    def _add_derived(self):
        df = self._merged
        if df.empty:
            return
        if "hy_oas" in df.columns and "ig_oas" in df.columns:
            df["hy_ig_spread"] = df["hy_oas"] - df["ig_oas"]
        if "treasury_10y" in df.columns and "hy_oas" in df.columns:
            df["all_in_hy_cost"] = df["treasury_10y"] + df["hy_oas"]
        if "treasury_10y" in df.columns and "ig_oas" in df.columns:
            df["all_in_ig_cost"] = df["treasury_10y"] + df["ig_oas"]
        if "treasury_10y" in df.columns and "breakeven_10y" in df.columns:
            df["real_yield_10y"] = df["treasury_10y"] - df["breakeven_10y"]
        if "breakeven_10y" in df.columns and "breakeven_5y" in df.columns:
            df["forward_5y5y_breakeven"] = 2 * df["breakeven_10y"] - df["breakeven_5y"]
        if "hyg" in df.columns and "lqd" in df.columns:
            df["hyg_lqd_ratio"] = df["hyg"] / df["lqd"]
        if "ciss_sovereign_italy" in df.columns and "ciss_sovereign_germany" in df.columns:
            df["ciss_sovereign_it_de_spread"] = df["ciss_sovereign_italy"] - df["ciss_sovereign_germany"]

    def list_series(self) -> dict[str, list[str]]:
        available = set(self._merged.columns)
        return {
            cat: [s for s in series if s in available]
            for cat, series in SERIES_CATEGORIES.items()
        }

    def all_series_names(self) -> list[str]:
        result = []
        for series_list in self.list_series().values():
            result.extend(series_list)
        return result

    def get_series(self, names: list[str], start=None, end=None) -> pd.DataFrame:
        available = [n for n in names if n in self._merged.columns]
        if not available:
            return pd.DataFrame()
        df = self._merged[available]
        if start:
            df = df[df.index >= pd.Timestamp(start)]
        if end:
            df = df[df.index <= pd.Timestamp(end)]
        return df

    def get_observed_series(self, names: list[str], start=None, end=None) -> pd.DataFrame:
        available = [n for n in names if n in self._observed.columns]
        if not available:
            return pd.DataFrame()
        df = self._observed[available]
        if start:
            df = df[df.index >= pd.Timestamp(start)]
        if end:
            df = df[df.index <= pd.Timestamp(end)]
        return df

    def with_observations(self, observations: dict[str, tuple[pd.Timestamp, float]]) -> "DataManager":
        dm = DataManager.__new__(DataManager)
        dm._fred = self._fred
        dm._yfinance = self._yfinance
        dm._ecb = self._ecb
        dm._observed = self._observed.copy()
        for series_name, (as_of, value) in observations.items():
            if series_name not in dm._observed.columns:
                continue
            timestamp = pd.Timestamp(as_of).normalize()
            dm._observed.loc[timestamp, series_name] = value
        dm._observed = dm._observed.sort_index()
        dm._merged = dm._observed.ffill()
        dm._add_derived()
        return dm

    def get_thresholds(self, series_name: str) -> list[dict] | None:
        return THRESHOLDS.get(series_name)

    def date_range(self) -> tuple[pd.Timestamp, pd.Timestamp]:
        if self._merged.empty:
            return pd.Timestamp("2018-01-01"), pd.Timestamp.today()
        return self._merged.index.min(), self._merged.index.max()

    def percentile_rank(self, series_name: str, window: int | None = None) -> pd.Series:
        if series_name not in self._merged.columns:
            return pd.Series(dtype=float)
        s = self._merged[series_name].dropna()
        if window:
            return s.rolling(window).apply(lambda x: (x.iloc[-1] >= x).sum() / len(x) * 100, raw=False)
        return s.rank(pct=True) * 100

    def rolling_zscore(self, series_name: str, window: int = 252) -> pd.Series:
        if series_name not in self._merged.columns:
            return pd.Series(dtype=float)
        s = self._merged[series_name].dropna()
        roll_mean = s.rolling(window).mean()
        roll_std = s.rolling(window).std()
        return (s - roll_mean) / roll_std

    def is_inverted(self, series_name: str) -> bool:
        return series_name in INVERTED_POLARITY
