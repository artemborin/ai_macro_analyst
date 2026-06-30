"""Market calendar and data freshness helpers."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Iterable

import pandas as pd


FRESHNESS_CURRENT = "current"
FRESHNESS_HOLIDAY_CARRY_FORWARD = "holiday_carry_forward"
FRESHNESS_STALE = "stale"
FRESHNESS_NO_DATA = "no_data"


def parse_date(value: str | date | datetime | pd.Timestamp | None) -> date | None:
    if value is None:
        return None
    if isinstance(value, pd.Timestamp):
        return value.date()
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.fromisoformat(str(value)).date()


def us_market_holidays(year: int) -> set[date]:
    """Return regular full-day US equity market holidays for a year."""

    holidays = {
        _observed_fixed_holiday(year, 1, 1),
        _nth_weekday(year, 1, 0, 3),   # Martin Luther King Jr. Day
        _nth_weekday(year, 2, 0, 3),   # Washington's Birthday
        _good_friday(year),
        _last_weekday(year, 5, 0),     # Memorial Day
        _observed_fixed_holiday(year, 6, 19),
        _observed_fixed_holiday(year, 7, 4),
        _nth_weekday(year, 9, 0, 1),   # Labor Day
        _nth_weekday(year, 11, 3, 4),  # Thanksgiving
        _observed_fixed_holiday(year, 12, 25),
    }
    return {holiday for holiday in holidays if holiday.year == year}


def is_us_market_day(day: date) -> bool:
    return day.weekday() < 5 and day not in us_market_holidays(day.year)


def previous_us_market_day(day: date) -> date:
    current = day - timedelta(days=1)
    while not is_us_market_day(current):
        current -= timedelta(days=1)
    return current


def expected_market_data_as_of(run_date: date) -> date:
    if is_us_market_day(run_date):
        return run_date
    return previous_us_market_day(run_date)


def build_data_freshness(
    run_date: str | date | datetime | pd.Timestamp,
    market_dates: Iterable[str | date | datetime | pd.Timestamp | None],
    *,
    max_allowed_lag_days: int = 3,
    source_dates: dict[str, str | date | datetime | pd.Timestamp | None] | None = None,
) -> dict:
    """Summarize whether market data is fresh enough for synthesis."""

    parsed_run_date = parse_date(run_date)
    if parsed_run_date is None:
        raise ValueError("run_date is required")

    parsed_market_dates = [parsed for value in market_dates if (parsed := parse_date(value)) is not None]
    expected_as_of = expected_market_data_as_of(parsed_run_date)

    if not parsed_market_dates:
        status = FRESHNESS_NO_DATA
        market_data_as_of = None
        max_lag_days = None
    else:
        market_data_as_of = max(parsed_market_dates)
        max_lag_days = (parsed_run_date - market_data_as_of).days
        if market_data_as_of >= expected_as_of:
            status = FRESHNESS_CURRENT if is_us_market_day(parsed_run_date) else FRESHNESS_HOLIDAY_CARRY_FORWARD
        elif max_lag_days <= max_allowed_lag_days:
            status = FRESHNESS_CURRENT
        else:
            status = FRESHNESS_STALE

    parsed_source_dates = {
        name: parse_date(value).isoformat()
        for name, value in (source_dates or {}).items()
        if parse_date(value) is not None
    }

    return {
        "status": status,
        "run_date": parsed_run_date.isoformat(),
        "market_data_as_of": market_data_as_of.isoformat() if market_data_as_of else None,
        "expected_market_data_as_of": expected_as_of.isoformat(),
        "max_lag_days": max_lag_days,
        "max_allowed_lag_days": max_allowed_lag_days,
        "is_market_day": is_us_market_day(parsed_run_date),
        "source_dates": parsed_source_dates,
    }


def _observed_fixed_holiday(year: int, month: int, day: int) -> date:
    holiday = date(year, month, day)
    if holiday.weekday() == 5:
        return holiday - timedelta(days=1)
    if holiday.weekday() == 6:
        return holiday + timedelta(days=1)
    return holiday


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    current = date(year, month, 1)
    while current.weekday() != weekday:
        current += timedelta(days=1)
    return current + timedelta(days=7 * (n - 1))


def _last_weekday(year: int, month: int, weekday: int) -> date:
    if month == 12:
        current = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        current = date(year, month + 1, 1) - timedelta(days=1)
    while current.weekday() != weekday:
        current -= timedelta(days=1)
    return current


def _good_friday(year: int) -> date:
    return _easter_sunday(year) - timedelta(days=2)


def _easter_sunday(year: int) -> date:
    # Meeus/Jones/Butcher Gregorian algorithm.
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)
