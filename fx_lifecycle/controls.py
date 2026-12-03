"""One automated control per hand-off in the lifecycle. Each returns the breaks it finds."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Dict, List, Tuple

from .dates import forward_value_date, is_business_day, spot_date
from .pricing import bps_diff, cip_forward, notional_usd, pfe_usd
from .static_data import (CLIENTS, CLS_CURRENCIES, CONFIRMATION_CUTOFF, FIX, FIX_ORDER_CUTOFF, FIX_TOLERANCE_BPS,
                          PRICE_TOLERANCE_BPS, RISK_ORDER_VALIDITY_MIN, SPOT, VALID_TENORS)
from .trades import Trade

HIGH, MEDIUM, LOW = "HIGH", "MEDIUM", "LOW"
STAGES = {"OC": "1 Order capture", "PT": "2 Pre-trade", "EX": "3 Execution",
          "CF": "4 Booking & confirmation", "ST": "5 Settlement"}


@dataclass(frozen=True)
class Break:
    trade_id: str
    stage: str
    control_id: str
    control: str
    severity: str
    detail: str


def _break(trade: Trade, control_id: str, control: str, severity: str, detail: str) -> Break:
    return Break(trade.order.trade_id, STAGES[control_id[:2]], control_id, control, severity, detail)


def _fmt(value) -> str:
    if isinstance(value, float):
        return f"{value:,.0f}" if abs(value) >= 1000 else f"{value:.6f}"
    return str(value)


def _same(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= 1e-9 * max(1.0, abs(b))
    return a == b


def order_capture(trade: Trade) -> List[Break]:
    order, breaks = trade.order, []
    missing = [f for f in ("client_id", "pair", "side", "notional", "tenor_months", "instruction")
               if getattr(order, f) in (None, "")]
    if missing:
        breaks.append(_break(trade, "OC1", "Order complete", HIGH, f"missing {', '.join(missing)}"))

    problems = []
    if order.pair is not None and order.pair not in SPOT:
        problems.append(f"unsupported currency pair {order.pair}")
    if order.side is not None and order.side not in ("BUY", "SELL"):
        problems.append(f"invalid side {order.side}")
    if order.tenor_months is not None and order.tenor_months not in VALID_TENORS:
        problems.append(f"invalid tenor {order.tenor_months}M")
    if order.instruction is not None and order.instruction not in ("FIX", "RISK"):
        problems.append(f"invalid instruction {order.instruction}")
    if problems:
        breaks.append(_break(trade, "OC2", "Valid instrument", HIGH, "; ".join(problems)))

    client = CLIENTS.get(order.client_id) if order.client_id else None
    if order.client_id and client is None:
        breaks.append(_break(trade, "OC3", "Known client", HIGH, f"client {order.client_id} not in static data"))
    if client and order.pair in SPOT and order.notional:
        usd = notional_usd(order.notional, order.pair)
        if usd > client.max_ticket_usd:
            breaks.append(_break(trade, "OC4", "Ticket size limit", HIGH,
                                 f"USD {usd / 1e6:,.0f}m vs maximum {client.max_ticket_usd / 1e6:,.0f}m"))
    return breaks


def pre_trade(trade: Trade, utilisation: Dict[str, float]) -> Tuple[List[Break], float]:
    order = trade.order
    client = CLIENTS[order.client_id]
    pfe = pfe_usd(order.notional, order.pair, order.tenor_months)
    used = utilisation.get(order.client_id, 0.0)
    if used + pfe > client.pfe_limit_usd:
        return [_break(trade, "PT1", "Credit limit (PFE)", HIGH,
                       f"trade PFE USD {pfe / 1e6:.2f}m takes usage to {(used + pfe) / 1e6:.2f}m "
                       f"vs limit {client.pfe_limit_usd / 1e6:.2f}m")], pfe
    return [], pfe


def execution(trade: Trade) -> Tuple[List[Break], float, date, date]:
    order, fill, breaks = trade.order, trade.execution, []
    spot = spot_date(order.trade_date, order.pair)
    value = forward_value_date(order.trade_date, order.pair, order.tenor_months)
    model = cip_forward(SPOT[order.pair], order.pair, (value - spot).days)

    diff = bps_diff(fill.rate, model)
    tolerance = PRICE_TOLERANCE_BPS.get(order.pair, PRICE_TOLERANCE_BPS["default"])
    if abs(diff) > tolerance:
        breaks.append(_break(trade, "EX1", "Price vs model forward", HIGH,
                             f"{diff:+.1f} bps from CIP forward {model:.6f} (tolerance {tolerance:.0f} bps)"))

    if order.instruction == "FIX":
        if order.order_time.time() > FIX_ORDER_CUTOFF:
            breaks.append(_break(trade, "EX2", "Order timing", HIGH,
                                 f"fix order received {order.order_time:%H:%M}, after the {FIX_ORDER_CUTOFF:%H:%M} cut-off"))
        slippage = bps_diff(fill.exec_spot, FIX[order.pair])
        if abs(slippage) > FIX_TOLERANCE_BPS:
            breaks.append(_break(trade, "EX3", "Fix order filled at fix", HIGH,
                                 f"spot {fill.exec_spot:.6f} is {slippage:+.2f} bps from the fix {FIX[order.pair]:.6f}"))
    else:
        age = (fill.exec_time - order.order_time).total_seconds() / 60
        if age > RISK_ORDER_VALIDITY_MIN:
            breaks.append(_break(trade, "EX2", "Order timing", HIGH,
                                 f"executed {age:.0f} min after the order (validity {RISK_ORDER_VALIDITY_MIN} min)"))
    return breaks, model, spot, value


def booking_and_confirmation(trade: Trade) -> List[Break]:
    order, fill, booked, confirm, breaks = trade.order, trade.execution, trade.booking, trade.confirmation, []

    executed = {"client_id": order.client_id, "pair": order.pair, "side": order.side,
                "notional": order.notional, "rate": fill.rate}
    diffs = [f"{field}: booked {_fmt(getattr(booked, field))} vs executed {_fmt(value)}"
             for field, value in executed.items() if not _same(getattr(booked, field), value)]
    if diffs:
        breaks.append(_break(trade, "CF1", "Booking matches execution", HIGH, "; ".join(diffs)))

    if confirm is None:
        breaks.append(_break(trade, "CF3", "Confirmation by cut-off", HIGH, "no counterparty confirmation received"))
        return breaks
    mismatches = [f"{field}: ours {_fmt(getattr(booked, field))} vs theirs {_fmt(getattr(confirm, field))}"
                  for field in ("pair", "side", "notional", "rate", "value_date")
                  if not _same(getattr(booked, field), getattr(confirm, field))]
    if mismatches:
        breaks.append(_break(trade, "CF2", "Confirmation matched", HIGH, "; ".join(mismatches)))
    cutoff = datetime.combine(order.trade_date, CONFIRMATION_CUTOFF)
    if confirm.received_time > cutoff:
        breaks.append(_break(trade, "CF3", "Confirmation by cut-off", MEDIUM,
                             f"received {confirm.received_time:%H:%M}, after the {CONFIRMATION_CUTOFF:%H:%M} cut-off"))
    return breaks


def settlement(trade: Trade, expected_value_date: date) -> Tuple[List[Break], str]:
    order, booked, breaks = trade.order, trade.booking, []
    ccys = (order.pair[:3], order.pair[3:])

    if booked.value_date != expected_value_date or not is_business_day(booked.value_date, ccys):
        breaks.append(_break(trade, "ST1", "Value date per convention", HIGH,
                             f"booked {booked.value_date} ({booked.value_date:%a}) vs expected "
                             f"{expected_value_date} ({expected_value_date:%a})"))

    client = CLIENTS[order.client_id]
    bad = [f"{ccy}: {booked.ssi.get(ccy)} vs static {client.ssi[ccy]}" for ccy in ccys if booked.ssi.get(ccy) != client.ssi[ccy]]
    if bad:
        breaks.append(_break(trade, "ST2", "SSI matches static data", HIGH, "; ".join(bad)))

    if set(ccys) <= CLS_CURRENCIES:
        return breaks, "CLS"
    non_cls = "/".join(sorted(set(ccys) - CLS_CURRENCIES))
    breaks.append(_break(trade, "ST3", "Settlement routing", LOW,
                         f"{non_cls} is not CLS-eligible: gross bilateral settlement carries principal (Herstatt) risk"))
    return breaks, "BILATERAL"
