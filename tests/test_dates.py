from datetime import date

from fx_lifecycle.dates import add_months, forward_value_date, modified_following, spot_date


def test_spot_is_t_plus_2_and_skips_the_weekend():
    assert spot_date(date(2026, 9, 17), "GBPUSD") == date(2026, 9, 21)  # Thu -> Mon


def test_spot_rolls_over_japanese_holidays():
    # 21, 22 and 23 Sep 2026 are Japanese holidays
    assert spot_date(date(2026, 9, 18), "GBPJPY") == date(2026, 9, 25)


def test_usdcad_spot_is_t_plus_1():
    assert spot_date(date(2026, 9, 14), "USDCAD") == date(2026, 9, 15)


def test_forward_value_date_rolls_past_us_thanksgiving():
    # spot 26 Oct 2026, +1M lands on Thanksgiving (26 Nov)
    assert forward_value_date(date(2026, 10, 22), "EURUSD", 1) == date(2026, 11, 27)


def test_modified_following_rolls_back_at_month_end():
    # 31 Oct 2026 is a Saturday; rolling forward would cross into November
    assert modified_following(date(2026, 10, 31), ("GBP", "USD")) == date(2026, 10, 30)


def test_add_months_clamps_to_month_end():
    assert add_months(date(2027, 1, 31), 1) == date(2027, 2, 28)
