"""Spot and forward value dates using business days common to both currencies."""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from typing import Iterable

from .static_data import HOLIDAYS, T_PLUS_ONE_PAIRS


def currencies(pair: str) -> tuple:
    return pair[:3], pair[3:]


def is_business_day(day: date, ccys: Iterable[str]) -> bool:
    if day.weekday() >= 5:
        return False
    return all(day not in HOLIDAYS.get(ccy, set()) for ccy in ccys)


def add_business_days(day: date, count: int, ccys: Iterable[str]) -> date:
    ccys = tuple(ccys)
    while count > 0:
        day += timedelta(days=1)
        if is_business_day(day, ccys):
            count -= 1
    return day


def spot_date(trade_date: date, pair: str) -> date:
    """T+2 (T+1 for USD/CAD and USD/TRY), counting days that are business days in both currencies."""
    lag = 1 if pair in T_PLUS_ONE_PAIRS else 2
    return add_business_days(trade_date, lag, currencies(pair))


def add_months(day: date, months: int) -> date:
    index = day.month - 1 + months
    year, month = day.year + index // 12, index % 12 + 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def modified_following(day: date, ccys: Iterable[str]) -> date:
    """Roll forward to a good business day, unless that crosses into the next month; then roll back."""
    ccys = tuple(ccys)
    rolled = day
    while not is_business_day(rolled, ccys):
        rolled += timedelta(days=1)
    if rolled.month != day.month:
        rolled = day
        while not is_business_day(rolled, ccys):
            rolled -= timedelta(days=1)
    return rolled


def forward_value_date(trade_date: date, pair: str, tenor_months: int) -> date:
    return modified_following(add_months(spot_date(trade_date, pair), tenor_months), currencies(pair))
