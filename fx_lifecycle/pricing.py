"""Forward pricing by covered interest parity, plus exposure measures."""
from __future__ import annotations

from math import sqrt

from .static_data import ANNUAL_VOL, DAY_COUNT, DEPOSIT_RATES, PFE_Z_95, USD_PER_UNIT


def cip_forward(spot: float, pair: str, days: int, rates: dict = DEPOSIT_RATES) -> float:
    """F = S x (1 + r_quote x d / basis_quote) / (1 + r_base x d / basis_base)."""
    base, quote = pair[:3], pair[3:]
    return spot * (1 + rates[quote] * days / DAY_COUNT[quote]) / (1 + rates[base] * days / DAY_COUNT[base])


def pip_factor(pair: str) -> int:
    return 100 if pair.endswith("JPY") else 10_000


def forward_points(spot: float, forward: float, pair: str) -> float:
    return (forward - spot) * pip_factor(pair)


def bps_diff(value: float, reference: float) -> float:
    return (value / reference - 1) * 10_000


def notional_usd(notional: float, pair: str) -> float:
    return notional * USD_PER_UNIT[pair[:3]]


def pfe_usd(notional: float, pair: str, tenor_months: int) -> float:
    """95% one-tailed potential future exposure with square-root-of-time scaling."""
    return notional_usd(notional, pair) * ANNUAL_VOL[pair] * PFE_Z_95 * sqrt(tenor_months / 12)
