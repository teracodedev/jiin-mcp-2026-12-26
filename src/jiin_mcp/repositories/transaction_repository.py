"""入出金と費目マスターの読み取り。備考や口座情報は取得しない。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.query import fetch_all, fetch_one, ident
from jiin_mcp.database.schema_mapping import (
    COLUMNS,
    HOUSEHOLD_TABLE,
    TRANSACTION_CATEGORY_TABLE,
    TRANSACTION_TABLE,
)
from jiin_mcp.repositories.common import as_text
from jiin_mcp.utils.dates import as_date
from jiin_mcp.utils.money import json_amount, to_decimal
from jiin_mcp.utils.normalization import like_pattern


def list_categories(
    settings: Settings,
    *,
    name_filter: str | None,
    limit: int,
    offset: int,
) -> tuple[list[dict[str, Any]], int]:
    clauses: list[str] = []
    params: list[Any] = []
    if name_filter:
        clauses.append(f"{ident(COLUMNS.category_name)} LIKE ?")
        params.append(like_pattern(name_filter, "partial"))
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    count_sql = f"SELECT COUNT(*) AS n FROM {ident(TRANSACTION_CATEGORY_TABLE)} {where}"
    total_row = fetch_one(settings, count_sql, params)
    total = int(total_row["n"]) if total_row and total_row.get("n") is not None else 0
    sql = f"""
SELECT TOP {int(offset + limit)}
    {ident(COLUMNS.transaction_category_id)} AS category_id,
    {ident(COLUMNS.category_name)} AS category_name,
    {ident(COLUMNS.display_order)} AS display_order
FROM {ident(TRANSACTION_CATEGORY_TABLE)}
{where}
ORDER BY {ident(COLUMNS.display_order)}, {ident(COLUMNS.transaction_category_id)}
"""
    rows = fetch_all(settings, sql, params)
    page = rows[offset : offset + limit]
    return [_category(row) for row in page], total


def search_transactions(
    settings: Settings,
    *,
    household_id: int | None,
    category_id: int | None,
    transaction_type: str | None,
    date_from: date | None,
    date_to: date | None,
    after_id: int | None,
    limit: int,
    include_household: bool,
) -> list[dict[str, Any]]:
    clauses, params = _filters(
        household_id=household_id,
        category_id=category_id,
        transaction_type=transaction_type,
        date_from=date_from,
        date_to=date_to,
        after_id=after_id,
    )
    household_sql = (
        f", t.{ident(COLUMNS.household_id)} AS household_id" if include_household else ""
    )
    sql = f"""
SELECT TOP {int(limit)}
    t.{ident(COLUMNS.transaction_id)} AS transaction_id,
    t.{ident(COLUMNS.transaction_date)} AS transaction_date,
    t.{ident(COLUMNS.transaction_category_id)} AS category_id,
    c.{ident(COLUMNS.category_name)} AS category_name,
    t.{ident(COLUMNS.income_amount)} AS income_amount,
    t.{ident(COLUMNS.expense_amount)} AS expense_amount
    {household_sql}
FROM {ident(TRANSACTION_TABLE)} AS t
LEFT JOIN {ident(TRANSACTION_CATEGORY_TABLE)} AS c
    ON t.{ident(COLUMNS.transaction_category_id)} = c.{ident(COLUMNS.transaction_category_id)}
WHERE {" AND ".join(clauses)}
ORDER BY t.{ident(COLUMNS.transaction_id)}
"""
    return [
        _transaction(row, include_household=include_household)
        for row in fetch_all(settings, sql, params)
    ]


def summarize_transactions(
    settings: Settings,
    *,
    household_id: int | None,
    category_id: int | None,
    transaction_type: str | None,
    date_from: date | None,
    date_to: date | None,
) -> dict[str, Any]:
    clauses, params = _filters(
        household_id=household_id,
        category_id=category_id,
        transaction_type=transaction_type,
        date_from=date_from,
        date_to=date_to,
        after_id=None,
    )
    sql = f"""
SELECT
    COUNT(*) AS n,
    SUM(t.{ident(COLUMNS.income_amount)}) AS income_total,
    SUM(t.{ident(COLUMNS.expense_amount)}) AS expense_total,
    SUM(IIF(t.{ident(COLUMNS.income_amount)} IS NULL, 1, 0)) AS unknown_income,
    SUM(IIF(t.{ident(COLUMNS.expense_amount)} IS NULL, 1, 0)) AS unknown_expense
FROM {ident(TRANSACTION_TABLE)} AS t
WHERE {" AND ".join(clauses)}
"""
    row = fetch_one(settings, sql, params) or {}
    return {
        "record_count": int(row.get("n") or 0),
        "income_total": json_amount(row.get("income_total")),
        "expense_total": json_amount(row.get("expense_total")),
        "unknown_income_count": int(row.get("unknown_income") or 0),
        "unknown_expense_count": int(row.get("unknown_expense") or 0),
    }


def household_name(settings: Settings, household_id: int) -> str | None:
    sql = (
        f"SELECT {ident(COLUMNS.name)} AS name FROM {ident(HOUSEHOLD_TABLE)} "
        f"WHERE {ident(COLUMNS.household_id)} = ?"
    )
    row = fetch_one(settings, sql, (household_id,))
    if row is None:
        return None
    return as_text(row.get("name"))


def household_exists(settings: Settings, household_id: int) -> bool:
    sql = (
        f"SELECT {ident(COLUMNS.household_id)} AS household_id FROM {ident(HOUSEHOLD_TABLE)} "
        f"WHERE {ident(COLUMNS.household_id)} = ?"
    )
    return fetch_one(settings, sql, (household_id,)) is not None


def paid_by_household(
    settings: Settings,
    *,
    household_id: int,
    category_ids: tuple[int, ...],
    date_from: date | None,
    date_to: date | None,
) -> dict[str, Any]:
    if not category_ids:
        return {"paid_amount": 0, "payment_count": 0, "last_payment_date": None}
    placeholders = ",".join("?" for _ in category_ids)
    clauses = [
        f"{ident(COLUMNS.household_id)} = ?",
        f"{ident(COLUMNS.transaction_category_id)} IN ({placeholders})",
    ]
    params: list[Any] = [household_id, *category_ids]
    if date_from is not None:
        clauses.append(f"{ident(COLUMNS.transaction_date)} >= ?")
        params.append(date_from)
    if date_to is not None:
        clauses.append(f"{ident(COLUMNS.transaction_date)} <= ?")
        params.append(date_to)
    sql = f"""
SELECT
    SUM({ident(COLUMNS.income_amount)}) AS paid_amount,
    COUNT(*) AS payment_count,
    MAX({ident(COLUMNS.transaction_date)}) AS last_payment_date
FROM {ident(TRANSACTION_TABLE)}
WHERE {" AND ".join(clauses)}
"""
    row = fetch_one(settings, sql, params) or {}
    last = as_date(row.get("last_payment_date"))
    return {
        "paid_amount": json_amount(row.get("paid_amount")) if row.get("payment_count") else 0,
        "payment_count": int(row.get("payment_count") or 0),
        "last_payment_date": last.isoformat() if last else None,
        "paid_decimal": to_decimal(row.get("paid_amount")),
    }


def paid_by_households(
    settings: Settings,
    *,
    household_ids: list[int],
    category_ids: tuple[int, ...],
    date_from: date | None,
    date_to: date | None,
) -> dict[int, dict[str, Any]]:
    empty = {
        "paid_amount": 0,
        "payment_count": 0,
        "last_payment_date": None,
        "paid_decimal": None,
    }
    result = {household_id: dict(empty) for household_id in household_ids}
    if not household_ids or not category_ids:
        return result
    household_ph = ",".join("?" for _ in household_ids)
    category_ph = ",".join("?" for _ in category_ids)
    clauses = [
        f"{ident(COLUMNS.household_id)} IN ({household_ph})",
        f"{ident(COLUMNS.transaction_category_id)} IN ({category_ph})",
    ]
    params: list[Any] = [*household_ids, *category_ids]
    if date_from is not None:
        clauses.append(f"{ident(COLUMNS.transaction_date)} >= ?")
        params.append(date_from)
    if date_to is not None:
        clauses.append(f"{ident(COLUMNS.transaction_date)} <= ?")
        params.append(date_to)
    sql = f"""
SELECT
    {ident(COLUMNS.household_id)} AS household_id,
    SUM({ident(COLUMNS.income_amount)}) AS paid_amount,
    COUNT(*) AS payment_count,
    MAX({ident(COLUMNS.transaction_date)}) AS last_payment_date
FROM {ident(TRANSACTION_TABLE)}
WHERE {" AND ".join(clauses)}
GROUP BY {ident(COLUMNS.household_id)}
"""
    for row in fetch_all(settings, sql, params):
        household_id = int(row["household_id"])
        last = as_date(row.get("last_payment_date"))
        result[household_id] = {
            "paid_amount": json_amount(row.get("paid_amount")) if row.get("payment_count") else 0,
            "payment_count": int(row.get("payment_count") or 0),
            "last_payment_date": last.isoformat() if last else None,
            "paid_decimal": to_decimal(row.get("paid_amount")),
        }
    return result


def household_profiles(settings: Settings, household_ids: list[int]) -> dict[int, dict[str, Any]]:
    if not household_ids:
        return {}
    placeholders = ",".join("?" for _ in household_ids)
    district_sql = ""
    try:
        from jiin_mcp.database.query import table_columns

        columns = table_columns(settings, HOUSEHOLD_TABLE)
        if COLUMNS.district_id in columns:
            district_sql = f", {ident(COLUMNS.district_id)} AS district_id"
    except Exception:
        district_sql = ""
    sql = (
        f"SELECT {ident(COLUMNS.household_id)} AS household_id, "
        f"{ident(COLUMNS.name)} AS name{district_sql} "
        f"FROM {ident(HOUSEHOLD_TABLE)} "
        f"WHERE {ident(COLUMNS.household_id)} IN ({placeholders})"
    )
    profiles: dict[int, dict[str, Any]] = {}
    for row in fetch_all(settings, sql, household_ids):
        profiles[int(row["household_id"])] = {
            "name": as_text(row.get("name")),
            "district_id": row.get("district_id"),
        }
    return profiles


def _filters(
    *,
    household_id: int | None,
    category_id: int | None,
    transaction_type: str | None,
    date_from: date | None,
    date_to: date | None,
    after_id: int | None,
) -> tuple[list[str], list[Any]]:
    clauses = ["1 = 1"]
    params: list[Any] = []
    if household_id is not None:
        clauses.append(f"t.{ident(COLUMNS.household_id)} = ?")
        params.append(household_id)
    if category_id is not None:
        clauses.append(f"t.{ident(COLUMNS.transaction_category_id)} = ?")
        params.append(category_id)
    if transaction_type == "income":
        clauses.append(f"t.{ident(COLUMNS.income_amount)} IS NOT NULL")
    elif transaction_type == "expense":
        clauses.append(f"t.{ident(COLUMNS.expense_amount)} IS NOT NULL")
    if date_from is not None:
        clauses.append(f"t.{ident(COLUMNS.transaction_date)} >= ?")
        params.append(date_from)
    if date_to is not None:
        clauses.append(f"t.{ident(COLUMNS.transaction_date)} <= ?")
        params.append(date_to)
    if after_id is not None:
        clauses.append(f"t.{ident(COLUMNS.transaction_id)} > ?")
        params.append(after_id)
    return clauses, params


def _category(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "category_id": int(row["category_id"]),
        "category_name": as_text(row.get("category_name")),
        "display_order": row.get("display_order"),
    }


def _transaction(row: dict[str, Any], *, include_household: bool) -> dict[str, Any]:
    income = json_amount(row.get("income_amount"))
    expense = json_amount(row.get("expense_amount"))
    if income is not None and expense is None:
        tx_type = "income"
        amount = income
    elif expense is not None and income is None:
        tx_type = "expense"
        amount = expense
    elif income is not None and expense is not None:
        tx_type = "both"
        amount = None
    else:
        tx_type = "unknown"
        amount = None
    day = as_date(row.get("transaction_date"))
    item = {
        "transaction_id": int(row["transaction_id"]),
        "transaction_date": day.isoformat() if day else None,
        "category_id": row.get("category_id"),
        "category_name": as_text(row.get("category_name")),
        "transaction_type": tx_type,
        "amount": amount,
        "income_amount": income,
        "expense_amount": expense,
        "currency": "JPY",
        "fiscal_year": None,
        "payment_year": None,
        "cancel_status": None,
        "refund_status": None,
    }
    if include_household and row.get("household_id") is not None:
        item["household_id"] = str(int(row["household_id"]))
    return item
