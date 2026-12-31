"""金額計算。float は使わず、NULL と 0 を区別する。"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

CURRENCY = "JPY"


def to_decimal(value: object) -> Decimal | None:
    """不明な金額は None。0 は Decimal(0)。"""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int):
        return Decimal(value)
    if isinstance(value, float):
        # Access から float で来た場合も二進誤差を避けるため文字列経由にする。
        return Decimal(str(value))
    try:
        return Decimal(str(value).strip())
    except InvalidOperation, ValueError, AttributeError:
        return None


def json_amount(value: object) -> int | str | None:
    """JSON向け。整数円はそのまま、端数がある場合は丸めずに文字列で返す。"""
    amount = to_decimal(value)
    if amount is None:
        return None
    if amount == amount.to_integral_value():
        return int(amount)
    return format(amount, "f")


def add_amounts(values: list[object]) -> Decimal | None:
    total = Decimal(0)
    seen = False
    unknown = False
    for value in values:
        amount = to_decimal(value)
        if amount is None:
            if value is None:
                unknown = True
            continue
        seen = True
        total += amount
    if not seen:
        return None if unknown else Decimal(0)
    return total


def subtract_amounts(left: object, right: object) -> Decimal | None:
    first = to_decimal(left)
    second = to_decimal(right)
    if first is None or second is None:
        return None
    return first - second


def ratio_percent(numerator: object, denominator: object) -> Decimal | None:
    top = to_decimal(numerator)
    bottom = to_decimal(denominator)
    if top is None or bottom is None or bottom == 0:
        return None
    return (top / bottom) * Decimal(100)


def year_over_year_difference(current: object, previous: object) -> Decimal | None:
    return subtract_amounts(current, previous)


def year_over_year_ratio(current: object, previous: object) -> Decimal | None:
    return ratio_percent(current, previous)


def year_over_year_change_rate(current: object, previous: object) -> Decimal | None:
    diff = year_over_year_difference(current, previous)
    return ratio_percent(diff, previous)


def json_ratio(value: Decimal | None) -> float | None:
    if value is None:
        return None
    return float(value)


def money_payload(value: object) -> dict[str, Any]:
    return {"amount": json_amount(value), "currency": CURRENCY}
