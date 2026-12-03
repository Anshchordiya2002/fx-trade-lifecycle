"""Illustrative static and market data.

Every number here is invented for demonstration. Spot rates, deposit rates and fixes are
round, internally consistent values, not live or historical market data. Holiday calendars
are a partial subset covering September 2026 to January 2027.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, time
from typing import Dict, Set

TRADE_DATES = [date(2026, 9, day) for day in range(14, 19)]  # Mon 14 - Fri 18 Sep 2026

SPOT: Dict[str, float] = {
    "GBPUSD": 1.3000,
    "EURGBP": 0.8600,
    "EURUSD": 1.1180,
    "GBPJPY": 190.00,
    "USDJPY": 146.15,
    "USDCAD": 1.3700,
    "USDTRY": 41.000,
}

# 4pm London fix, a few basis points away from the reference mid
FIX_OFFSET_BPS = {"GBPUSD": 1.2, "EURGBP": -0.8, "EURUSD": 0.5, "GBPJPY": 1.5, "USDJPY": -1.0, "USDCAD": 0.7, "USDTRY": 2.0}
FIX = {pair: spot * (1 + FIX_OFFSET_BPS[pair] / 10_000) for pair, spot in SPOT.items()}

DEPOSIT_RATES = {"USD": 0.0400, "GBP": 0.0375, "EUR": 0.0200, "JPY": 0.0050, "CAD": 0.0275, "TRY": 0.3000}
DAY_COUNT = {"USD": 360, "EUR": 360, "JPY": 360, "TRY": 360, "GBP": 365, "CAD": 365}  # money-market conventions

USD_PER_UNIT = {
    "USD": 1.0,
    "GBP": SPOT["GBPUSD"],
    "EUR": SPOT["EURUSD"],
    "JPY": 1 / SPOT["USDJPY"],
    "CAD": 1 / SPOT["USDCAD"],
    "TRY": 1 / SPOT["USDTRY"],
}

ANNUAL_VOL = {"GBPUSD": 0.08, "EURGBP": 0.06, "EURUSD": 0.07, "GBPJPY": 0.11, "USDJPY": 0.10, "USDCAD": 0.06, "USDTRY": 0.20}

T_PLUS_ONE_PAIRS = {"USDCAD", "USDTRY"}
CLS_CURRENCIES = {"AUD", "CAD", "CHF", "DKK", "EUR", "GBP", "HKD", "HUF", "ILS", "JPY",
                  "KRW", "MXN", "NOK", "NZD", "SEK", "SGD", "USD", "ZAR"}
VALID_TENORS = {1, 2, 3, 6, 12}


def _dates(*isos: str) -> Set[date]:
    return {date.fromisoformat(iso) for iso in isos}


HOLIDAYS: Dict[str, Set[date]] = {
    "USD": _dates("2026-09-07", "2026-10-12", "2026-11-11", "2026-11-26", "2026-12-25", "2027-01-01"),
    "GBP": _dates("2026-08-31", "2026-12-25", "2026-12-28", "2027-01-01"),
    "EUR": _dates("2026-12-25", "2027-01-01"),
    "JPY": _dates("2026-09-21", "2026-09-22", "2026-09-23", "2026-10-12", "2026-11-03", "2026-11-23",
                  "2026-12-31", "2027-01-01"),
    "CAD": _dates("2026-10-12", "2026-12-25", "2026-12-28", "2027-01-01"),
    "TRY": _dates("2026-10-29", "2027-01-01"),
}


@dataclass(frozen=True)
class Client:
    client_id: str
    name: str
    pfe_limit_usd: float
    max_ticket_usd: float
    ssi: Dict[str, str]


def _ssi(client_id: str) -> Dict[str, str]:
    return {ccy: f"SSI-{client_id}-{ccy}-01" for ccy in DEPOSIT_RATES}


CLIENTS = {client.client_id: client for client in [
    Client("PEN01", "UK Pension Scheme A", 1_000e6, 250e6, _ssi("PEN01")),
    Client("AM02", "Global Equity Fund B", 1_000e6, 250e6, _ssi("AM02")),
    Client("INS03", "Insurer C", 1_000e6, 250e6, _ssi("INS03")),
    Client("SWF04", "Sovereign Fund D", 1e6, 250e6, _ssi("SWF04")),  # deliberately small credit limit
]}
ACTIVE_CLIENTS = ["PEN01", "AM02", "INS03"]

# Control parameters
PRICE_TOLERANCE_BPS = {"default": 10.0, "USDTRY": 50.0}
FIX_TOLERANCE_BPS = 0.5
FIX_TIME = time(16, 0)
FIX_ORDER_CUTOFF = time(15, 45)
RISK_ORDER_VALIDITY_MIN = 30
CONFIRMATION_CUTOFF = time(18, 0)
PFE_Z_95 = 1.645
