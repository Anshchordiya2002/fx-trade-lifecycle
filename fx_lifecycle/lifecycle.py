"""Run trades through every stage, then summarise and report."""
from __future__ import annotations

import csv
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .controls import (HIGH, LOW, MEDIUM, STAGES, Break, booking_and_confirmation, execution, order_capture,
                       pre_trade, settlement)
from .pricing import forward_points
from .sample import FAULTS
from .static_data import SPOT
from .trades import Trade


@dataclass
class TradeResult:
    trade_id: str
    client_id: Optional[str]
    pair: Optional[str]
    side: Optional[str]
    notional: Optional[float]
    tenor_months: Optional[int]
    instruction: Optional[str]
    trade_date: date
    status: str = "STP"
    spot_date: Optional[date] = None
    value_date: Optional[date] = None
    model_forward: Optional[float] = None
    forward_points: Optional[float] = None
    executed_rate: Optional[float] = None
    settlement_method: Optional[str] = None
    base_amount: Optional[float] = None
    quote_amount: Optional[float] = None
    injected_fault: Optional[str] = None


def run(trades: List[Trade]) -> Tuple[List[TradeResult], List[Break]]:
    results, breaks = [], []
    utilisation: Dict[str, float] = {}
    for trade in sorted(trades, key=lambda t: (t.order.trade_date, t.order.order_time)):
        order = trade.order
        result = TradeResult(order.trade_id, order.client_id, order.pair, order.side, order.notional,
                             order.tenor_months, order.instruction, order.trade_date,
                             injected_fault=trade.injected_fault)
        found = order_capture(trade)
        if not any(b.severity == HIGH for b in found):
            credit, pfe = pre_trade(trade, utilisation)
            found += credit
            if not credit:  # only trades that pass the credit check consume limit
                utilisation[order.client_id] = utilisation.get(order.client_id, 0.0) + pfe

        if any(b.severity == HIGH for b in found):
            result.status = "BLOCKED"  # stopped before execution
        else:
            fill_breaks, model, spot, value = execution(trade)
            found += fill_breaks + booking_and_confirmation(trade)
            settle_breaks, method = settlement(trade, value)
            found += settle_breaks
            result.spot_date, result.value_date, result.model_forward = spot, value, model
            result.forward_points = forward_points(SPOT[order.pair], model, order.pair)
            result.executed_rate, result.settlement_method = trade.execution.rate, method
            result.base_amount, result.quote_amount = order.notional, order.notional * trade.execution.rate
            if any(b.severity in (HIGH, MEDIUM) for b in found):
                result.status = "EXCEPTION"
        results.append(result)
        breaks += found
    return sorted(results, key=lambda r: r.trade_id), breaks


def fault_coverage(results: List[TradeResult], breaks: List[Break]) -> Tuple[int, int]:
    fired = {(b.trade_id, b.control_id) for b in breaks}
    faulted = [r for r in results if r.injected_fault]
    caught = sum((r.trade_id, FAULTS[r.injected_fault]) in fired for r in faulted)
    return caught, len(faulted)


def summary(results: List[TradeResult], breaks: List[Break]) -> str:
    n = len(results)
    status = Counter(r.status for r in results)
    dates = sorted({r.trade_date for r in results})
    lines = [
        f"FX forward trade lifecycle: {n} trades, {dates[0]:%d %b} to {dates[-1]:%d %b %Y} (illustrative data)",
        "",
        f"Straight-through processing: {status['STP']}/{n} ({status['STP'] / n:.0%})",
        f"Blocked before execution:    {status['BLOCKED']}",
        f"Executed with exceptions:    {status['EXCEPTION']}",
        "",
        f"{'Stage':<28}{'HIGH':>6}{'MEDIUM':>8}{'LOW':>6}",
    ]
    by_stage = Counter((b.stage, b.severity) for b in breaks)
    for stage in STAGES.values():
        lines.append(f"{stage:<28}{by_stage[(stage, HIGH)]:>6}{by_stage[(stage, MEDIUM)]:>8}{by_stage[(stage, LOW)]:>6}")
    lines += ["", "Controls fired:"]
    for (control_id, control), count in sorted(Counter((b.control_id, b.control) for b in breaks).items()):
        lines.append(f"  {control_id}  {control:<28}{count:>3}")
    routing = Counter(r.settlement_method for r in results if r.settlement_method)
    caught, faulted = fault_coverage(results, breaks)
    lines += ["", f"Settlement routing: CLS {routing['CLS']}, bilateral {routing['BILATERAL']}",
              f"Injected faults caught by their intended control: {caught}/{faulted}"]
    return "\n".join(lines)


def write_reports(results: List[TradeResult], breaks: List[Break], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "trades.csv", "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(asdict(results[0])))
        writer.writeheader()
        for r in results:
            row = asdict(r)
            for key in ("model_forward", "executed_rate"):
                row[key] = f"{row[key]:.6f}" if row[key] is not None else ""
            for key in ("forward_points", "quote_amount"):
                row[key] = f"{row[key]:.2f}" if row[key] is not None else ""
            writer.writerow(row)
    with open(out_dir / "exceptions.csv", "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(Break.__dataclass_fields__))
        writer.writeheader()
        for b in sorted(breaks, key=lambda b: (b.stage, b.trade_id)):
            writer.writerow(asdict(b))
