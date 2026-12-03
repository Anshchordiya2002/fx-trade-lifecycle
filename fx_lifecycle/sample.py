"""Synthetic week of FX forward hedges, with optional injected operational faults."""
from __future__ import annotations

import random
from dataclasses import replace
from datetime import datetime, time, timedelta
from typing import List

from .dates import forward_value_date, spot_date
from .pricing import cip_forward, pip_factor
from .static_data import ACTIVE_CLIENTS, CLIENTS, FIX, FIX_TIME, SPOT, TRADE_DATES
from .trades import Booking, Confirmation, Execution, Order, Trade

PAIR_WEIGHTS = {"GBPUSD": 0.25, "EURGBP": 0.15, "EURUSD": 0.15, "USDJPY": 0.15, "GBPJPY": 0.10, "USDCAD": 0.10, "USDTRY": 0.10}
TENOR_WEIGHTS = {1: 0.6, 2: 0.1, 3: 0.2, 6: 0.1}

# fault -> control expected to catch it
FAULTS = {
    "missing_tenor": "OC1",
    "unsupported_pair": "OC2",
    "unknown_client": "OC3",
    "fat_finger_notional": "OC4",
    "credit_limit_breach": "PT1",
    "off_market_price": "EX1",
    "stale_risk_order": "EX2",
    "late_for_fix": "EX2",
    "fix_not_at_fix": "EX3",
    "booking_notional_error": "CF1",
    "confirmation_rate_mismatch": "CF2",
    "confirmation_value_date_mismatch": "CF2",
    "missing_confirmation": "CF3",
    "wrong_value_date": "ST1",
    "ssi_mismatch": "ST2",
}


def complete(order: Order, rng: random.Random) -> Trade:
    """Execute, book and confirm an order with no errors."""
    if order.instruction == "FIX":
        exec_time = datetime.combine(order.trade_date, FIX_TIME)
        exec_spot = FIX[order.pair]
    else:
        exec_time = order.order_time + timedelta(minutes=rng.randint(1, 10))
        exec_spot = SPOT[order.pair] * (1 + rng.uniform(-1.5, 1.5) / 10_000)
    value_date = forward_value_date(order.trade_date, order.pair, order.tenor_months)
    days = (value_date - spot_date(order.trade_date, order.pair)).days
    rate = round(cip_forward(exec_spot, order.pair, days) * (1 + rng.uniform(-1, 1) / 10_000), 6)
    received = min(exec_time + timedelta(minutes=rng.randint(15, 90)), datetime.combine(order.trade_date, time(17, 55)))
    return Trade(
        order=order,
        execution=Execution(exec_time, exec_spot, rate),
        booking=Booking(order.client_id, order.pair, order.side, order.notional, rate, value_date,
                        dict(CLIENTS[order.client_id].ssi)),
        confirmation=Confirmation(order.pair, order.side, order.notional, rate, value_date, received),
    )


def _clean_trade(index: int, rng: random.Random) -> Trade:
    trade_date = rng.choice(TRADE_DATES)
    order = Order(
        trade_id=f"FXF{index + 1:04d}",
        client_id=rng.choice(ACTIVE_CLIENTS),
        pair=rng.choices(list(PAIR_WEIGHTS), weights=list(PAIR_WEIGHTS.values()))[0],
        side=rng.choice(["BUY", "SELL"]),
        notional=rng.randint(5, 75) * 1_000_000.0,
        tenor_months=rng.choices(list(TENOR_WEIGHTS), weights=list(TENOR_WEIGHTS.values()))[0],
        instruction="FIX" if rng.random() < 0.6 else "RISK",
        trade_date=trade_date,
        order_time=datetime.combine(trade_date, time(9, 0)) + timedelta(minutes=rng.randint(0, 390)),
    )
    return complete(order, rng)


def apply_fault(trade: Trade, fault: str, rng: random.Random) -> Trade:
    order = replace(trade.order)
    if fault == "missing_tenor":
        order.tenor_months = None
        trade = replace(trade, order=order)
    elif fault == "unsupported_pair":
        order.pair = "GBPUDS"
        trade = replace(trade, order=order)
    elif fault == "unknown_client":
        order.client_id = "XYZ99"
        trade = replace(trade, order=order)
    elif fault == "fat_finger_notional":
        order.notional *= 1000
        trade = replace(trade, order=order)
    elif fault == "credit_limit_breach":
        order.client_id, order.notional, order.tenor_months = "SWF04", 40e6, 3
        trade = complete(order, rng)
    elif fault == "stale_risk_order":
        order.instruction = "RISK"
        trade = complete(order, rng)
        trade.execution.exec_time = order.order_time + timedelta(minutes=95)
        trade.confirmation.received_time = trade.execution.exec_time + timedelta(minutes=20)
    elif fault == "late_for_fix":
        order.instruction = "FIX"
        order.order_time = datetime.combine(order.trade_date, time(15, 52))
        trade = complete(order, rng)
    elif fault == "fix_not_at_fix":
        order.instruction = "FIX"
        trade = complete(order, rng)
        shift = 1 + 3 / 10_000
        trade.execution.exec_spot *= shift
        for record in (trade.execution, trade.booking, trade.confirmation):
            record.rate = round(record.rate * shift, 6)
    elif fault == "off_market_price":
        for record in (trade.execution, trade.booking, trade.confirmation):
            record.rate = round(record.rate * (1 + 60 / 10_000), 6)
    elif fault == "booking_notional_error":
        trade.booking.notional = order.notional * 10
    elif fault == "confirmation_rate_mismatch":
        trade.confirmation.rate = round(trade.confirmation.rate + 5 / pip_factor(order.pair), 6)
    elif fault == "confirmation_value_date_mismatch":
        trade.confirmation.value_date += timedelta(days=1)
    elif fault == "missing_confirmation":
        trade = replace(trade, confirmation=None)
    elif fault == "wrong_value_date":
        wrong = trade.booking.value_date + timedelta(days=1)
        trade.booking.value_date = wrong
        trade.confirmation.value_date = wrong
    elif fault == "ssi_mismatch":
        trade.booking.ssi[order.pair[3:]] = "SSI-UNVERIFIED-999"
    else:
        raise ValueError(f"unknown fault {fault}")
    trade.injected_fault = fault
    return trade


def generate(n: int = 50, seed: int = 7, inject_faults: bool = True) -> List[Trade]:
    rng = random.Random(seed)
    trades = [_clean_trade(i, rng) for i in range(n)]
    if inject_faults:
        for fault, index in zip(FAULTS, rng.sample(range(n), k=min(len(FAULTS), n))):
            trades[index] = apply_fault(trades[index], fault, rng)
    return trades
