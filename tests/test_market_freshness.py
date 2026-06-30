import tempfile
import unittest
from datetime import date
from pathlib import Path

import pandas as pd
import yaml

from src.data.freshness import build_data_freshness, expected_market_data_as_of, is_us_market_day
from src.data.market_stats import build_stats
from src.agents.market_synthesizer import _validate_stats_freshness


class MarketFreshnessTests(unittest.TestCase):
    def test_weekend_and_holiday_carry_forward(self):
        self.assertFalse(is_us_market_day(date(2026, 5, 24)))
        self.assertFalse(is_us_market_day(date(2026, 5, 25)))
        self.assertEqual(expected_market_data_as_of(date(2026, 5, 25)), date(2026, 5, 22))

        freshness = build_data_freshness(date(2026, 5, 24), [date(2026, 5, 22)])

        self.assertEqual(freshness["status"], "holiday_carry_forward")
        self.assertEqual(freshness["market_data_as_of"], "2026-05-22")
        self.assertEqual(freshness["expected_market_data_as_of"], "2026-05-22")

    def test_stale_market_data_is_flagged(self):
        freshness = build_data_freshness(date(2026, 5, 24), [date(2026, 5, 8)])

        self.assertEqual(freshness["status"], "stale")
        self.assertEqual(freshness["max_lag_days"], 16)

        with self.assertRaisesRegex(RuntimeError, "not fresh enough"):
            _validate_stats_freshness({"data_freshness": freshness})

        once_fresh = build_data_freshness(date(2026, 5, 24), [date(2026, 5, 22)])
        with self.assertRaisesRegex(RuntimeError, "not fresh enough"):
            _validate_stats_freshness({"data_freshness": once_fresh}, run_date=date(2026, 5, 26))

    def test_build_stats_uses_snapshot_overlay_for_freshness(self):
        dm = _FakeDataManager(_market_frame("2026-05-08"))
        with tempfile.TemporaryDirectory() as tmpdir:
            snapshot_path = Path(tmpdir) / "snapshot_2026-05-23.yaml"
            snapshot_path.write_text(
                yaml.dump(
                    {
                        "as_of_date": "2026-05-23",
                        "equities": {
                            "sp500": {"current": 6100.0, "as_of": "2026-05-22"},
                        },
                        "credit": {
                            "etfs": {
                                "hyg": {"current": 80.0, "as_of": "2026-05-22"},
                                "lqd": {"current": 110.0, "as_of": "2026-05-22"},
                            },
                            "spreads": {
                                "hy_oas": {"current": 2.8, "as_of": "2026-05-22"},
                                "ig_oas": {"current": 0.8, "as_of": "2026-05-22"},
                            },
                        },
                        "rates": {
                            "treasuries": {
                                "treasury_2y": {"current": 4.0, "as_of": "2026-05-22"},
                                "treasury_10y": {"current": 4.5, "as_of": "2026-05-22"},
                            }
                        },
                        "volatility": {
                            "vix": {"current": 16.0, "as_of": "2026-05-22"},
                        },
                    }
                )
            )

            stats = build_stats(dm=dm, run_date=pd.Timestamp("2026-05-24"), snapshot_path=snapshot_path)

        self.assertEqual(stats["as_of"], "2026-05-22")
        self.assertEqual(stats["market_data_as_of"], "2026-05-22")
        self.assertEqual(stats["data_freshness"]["status"], "holiday_carry_forward")
        self.assertEqual(stats["series"]["sp500"]["current"], 6100.0)


class _FakeDataManager:
    def __init__(self, frame: pd.DataFrame):
        self.frame = frame.sort_index().ffill()

    def source_max_dates(self):
        return {"test_history": self.frame.index.max()}

    def all_series_names(self):
        return list(self.frame.columns)

    def with_observations(self, observations):
        frame = self.frame.copy()
        for series_name, (as_of, value) in observations.items():
            frame.loc[pd.Timestamp(as_of), series_name] = value
        return _FakeDataManager(frame.sort_index().ffill())

    def date_range(self):
        return self.frame.index.min(), self.frame.index.max()

    def list_series(self):
        return {"Test": list(self.frame.columns)}

    def get_series(self, names, start=None, end=None):
        columns = [name for name in names if name in self.frame.columns]
        return self.frame[columns]


def _market_frame(end_date: str) -> pd.DataFrame:
    index = pd.bdate_range(end=pd.Timestamp(end_date), periods=260)
    return pd.DataFrame(
        {
            "treasury_2y": 3.9,
            "treasury_10y": 4.4,
            "hy_oas": 2.9,
            "ig_oas": 0.9,
            "hyg": 79.0,
            "lqd": 109.0,
            "sp500": 6000.0,
            "vix": 17.0,
        },
        index=index,
    )


if __name__ == "__main__":
    unittest.main()
