import pytest

from fx_lifecycle.pricing import cip_forward, forward_points, pfe_usd, pip_factor


def test_cip_forward_gbpusd_one_month():
    forward = cip_forward(1.30, "GBPUSD", 30)
    assert forward == pytest.approx(1.30 * (1 + 0.04 * 30 / 360) / (1 + 0.0375 * 30 / 365), rel=1e-12)
    assert forward > 1.30  # USD rate above GBP rate, so GBP trades at a forward premium


def test_high_yielding_currency_trades_at_a_forward_discount():
    forward = cip_forward(41.0, "USDTRY", 90)
    assert forward > 41.0  # more TRY per USD forward
    assert forward_points(41.0, forward, "USDTRY") > 0


def test_jpy_pairs_quote_pips_in_hundredths():
    assert pip_factor("USDJPY") == 100
    assert pip_factor("GBPUSD") == 10_000


def test_pfe_scales_with_square_root_of_time():
    assert pfe_usd(10e6, "GBPUSD", 3) / pfe_usd(10e6, "GBPUSD", 12) == pytest.approx(0.5)
