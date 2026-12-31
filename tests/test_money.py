"""金額計算の単体テスト。"""

from decimal import Decimal

from jiin_mcp.utils.money import (
    json_amount,
    ratio_percent,
    to_decimal,
    year_over_year_change_rate,
    year_over_year_difference,
    year_over_year_ratio,
)


def test_null_and_zero_are_distinct() -> None:
    assert to_decimal(None) is None
    assert to_decimal(0) == Decimal(0)
    assert json_amount(None) is None
    assert json_amount(0) == 0


def test_currency_and_decimal() -> None:
    assert json_amount(Decimal("10000.0000")) == 10000
    assert json_amount(Decimal("10.5")) == "10.5"
    assert to_decimal("123456789") == Decimal(123456789)


def test_negative_and_large() -> None:
    assert json_amount(-1) == -1
    assert json_amount(10**12) == 10**12


def test_rates_and_zero_division() -> None:
    assert year_over_year_difference(100, 80) == Decimal(20)
    assert year_over_year_ratio(100, 80) == Decimal("125")
    assert year_over_year_change_rate(100, 80) == Decimal("25")
    assert year_over_year_ratio(100, 0) is None
    assert ratio_percent(50, 0) is None
    assert ratio_percent(9250000, 10000000) == Decimal("92.5")
