"""Records that move through the lifecycle."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, Optional


@dataclass
class Order:
    trade_id: str
    client_id: Optional[str]
    pair: Optional[str]
    side: Optional[str]            # BUY or SELL the base currency
    notional: Optional[float]      # in base currency
    tenor_months: Optional[int]
    instruction: Optional[str]     # FIX = execute at the 4pm fix, RISK = immediate risk transfer
    trade_date: date
    order_time: datetime


@dataclass
class Execution:
    exec_time: datetime
    exec_spot: float
    rate: float                    # all-in forward rate


@dataclass
class Booking:
    client_id: str
    pair: str
    side: str
    notional: float
    rate: float
    value_date: date
    ssi: Dict[str, str]


@dataclass
class Confirmation:
    pair: str
    side: str
    notional: float
    rate: float
    value_date: date
    received_time: datetime


@dataclass
class Trade:
    order: Order
    execution: Execution
    booking: Booking
    confirmation: Optional[Confirmation]
    injected_fault: Optional[str] = None
