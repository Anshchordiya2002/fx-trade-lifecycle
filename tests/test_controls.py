import random

import pytest

from fx_lifecycle.controls import HIGH, MEDIUM
from fx_lifecycle.lifecycle import fault_coverage, run
from fx_lifecycle.sample import FAULTS, apply_fault, generate


def test_clean_book_is_fully_straight_through():
    results, breaks = run(generate(n=200, seed=11, inject_faults=False))
    assert all(r.status == "STP" for r in results)
    assert not [b for b in breaks if b.severity in (HIGH, MEDIUM)]


@pytest.mark.parametrize("fault, control", sorted(FAULTS.items()))
def test_each_fault_is_caught_by_its_control_and_nothing_else_breaks(fault, control):
    trades = generate(n=20, seed=3, inject_faults=False)
    trades[0] = apply_fault(trades[0], fault, random.Random(1))
    faulted_id = trades[0].order.trade_id

    results, breaks = run(trades)

    assert control in {b.control_id for b in breaks if b.trade_id == faulted_id}
    assert all(r.status == "STP" for r in results if r.trade_id != faulted_id)


def test_default_run_catches_every_injected_fault():
    trades = generate()
    results, breaks = run(trades)
    faulted = {t.order.trade_id for t in trades if t.injected_fault}

    assert len(faulted) == len(FAULTS)
    assert {r.trade_id for r in results if r.status != "STP"} == faulted
    assert fault_coverage(results, breaks) == (len(FAULTS), len(FAULTS))


def test_non_cls_currency_is_flagged_without_breaking_stp():
    results, breaks = run(generate(n=200, seed=11, inject_faults=False))
    try_trades = {r.trade_id for r in results if r.pair == "USDTRY"}
    assert try_trades
    assert {b.trade_id for b in breaks if b.control_id == "ST3"} == try_trades
    assert all(r.status == "STP" and r.settlement_method == "BILATERAL" for r in results if r.trade_id in try_trades)
