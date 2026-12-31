"""統計用の集計クエリ。個人を識別する列は取得しない。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.query import fetch_all, fetch_one, ident, table_columns
from jiin_mcp.database.schema_mapping import (
    CEMETERY_LOCATION_TABLE,
    CEMETERY_TABLE,
    COLUMNS,
    DISTRICT_TABLE,
    FAMILY_CLASS_DECEASED,
    FAMILY_CLASS_LIVING,
    FAMILY_TABLE,
    HOUSEHOLD_TABLE,
    LEDGER_CLASS_TABLE,
    REGION_TABLE,
    TRANSACTION_CATEGORY_TABLE,
    TRANSACTION_TABLE,
)
from jiin_mcp.repositories.common import as_text, load_era_starts
from jiin_mcp.utils.money import json_amount


def _count(settings: Settings, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> int:
    row = fetch_one(settings, sql, params)
    if row is None:
        return 0
    value = next(iter(row.values()))
    return int(value or 0)


def household_count(settings: Settings, ledger_class: int | None = None) -> int:
    if ledger_class is None:
        return _count(settings, f"SELECT COUNT(*) FROM {ident(HOUSEHOLD_TABLE)}")
    return _count(
        settings,
        f"SELECT COUNT(*) FROM {ident(HOUSEHOLD_TABLE)} WHERE {ident(COLUMNS.ledger_class)} = ?",
        (ledger_class,),
    )


def family_count(settings: Settings, family_class: int | None = None) -> int:
    if family_class is None:
        return _count(settings, f"SELECT COUNT(*) FROM {ident(FAMILY_TABLE)}")
    return _count(
        settings,
        f"SELECT COUNT(*) FROM {ident(FAMILY_TABLE)} WHERE {ident(COLUMNS.family_class)} = ?",
        (family_class,),
    )


def registered_people_count(settings: Settings) -> int:
    households = household_count(settings)
    living_family = family_count(settings, FAMILY_CLASS_LIVING)
    return households + living_family


def households_by_ledger(settings: Settings) -> list[dict[str, Any]]:
    sql = f"""
SELECT h.{ident(COLUMNS.ledger_class)} AS ledger_class,
       m.{ident(COLUMNS.ledger_class_name)} AS ledger_class_name,
       COUNT(*) AS household_count
FROM {ident(HOUSEHOLD_TABLE)} AS h
LEFT JOIN {ident(LEDGER_CLASS_TABLE)} AS m
  ON h.{ident(COLUMNS.ledger_class)} = m.{ident(COLUMNS.ledger_class)}
GROUP BY h.{ident(COLUMNS.ledger_class)}, m.{ident(COLUMNS.ledger_class_name)}
"""
    rows = fetch_all(settings, sql)
    return [
        {
            "ledger_class": row.get("ledger_class"),
            "ledger_class_name": as_text(row.get("ledger_class_name")),
            "household_count": int(row.get("household_count") or 0),
        }
        for row in rows
    ]


def households_by_district(settings: Settings) -> list[dict[str, Any]] | None:
    columns = table_columns(settings, HOUSEHOLD_TABLE)
    if COLUMNS.district_id not in columns:
        return None
    sql = f"""
SELECT h.{ident(COLUMNS.district_id)} AS district_id,
       d.{ident(COLUMNS.district_name)} AS district_name,
       COUNT(*) AS household_count
FROM {ident(HOUSEHOLD_TABLE)} AS h
LEFT JOIN {ident(DISTRICT_TABLE)} AS d
  ON h.{ident(COLUMNS.district_id)} = d.{ident(COLUMNS.district_id)}
GROUP BY h.{ident(COLUMNS.district_id)}, d.{ident(COLUMNS.district_name)}
"""
    try:
        rows = fetch_all(settings, sql)
    except Exception:
        sql = f"""
SELECT {ident(COLUMNS.district_id)} AS district_id, COUNT(*) AS household_count
FROM {ident(HOUSEHOLD_TABLE)}
GROUP BY {ident(COLUMNS.district_id)}
"""
        rows = fetch_all(settings, sql)
    return [
        {
            "district_id": row.get("district_id"),
            "district_name": as_text(row.get("district_name")),
            "household_count": int(row.get("household_count") or 0),
        }
        for row in rows
    ]


def households_by_region(settings: Settings) -> list[dict[str, Any]] | None:
    household_cols = table_columns(settings, HOUSEHOLD_TABLE)
    if COLUMNS.district_id not in household_cols:
        return None
    sql = f"""
SELECT r.{ident(COLUMNS.region_id)} AS region_id,
       r.{ident(COLUMNS.region_name)} AS region_name,
       COUNT(*) AS household_count
FROM ({ident(HOUSEHOLD_TABLE)} AS h
LEFT JOIN {ident(DISTRICT_TABLE)} AS d
  ON h.{ident(COLUMNS.district_id)} = d.{ident(COLUMNS.district_id)})
LEFT JOIN {ident(REGION_TABLE)} AS r
  ON d.{ident(COLUMNS.region_id)} = r.{ident(COLUMNS.region_id)}
GROUP BY r.{ident(COLUMNS.region_id)}, r.{ident(COLUMNS.region_name)}
"""
    try:
        rows = fetch_all(settings, sql)
    except Exception:
        return None
    return [
        {
            "region_id": row.get("region_id"),
            "region_name": as_text(row.get("region_name")),
            "household_count": int(row.get("household_count") or 0),
        }
        for row in rows
    ]


def new_households_by_year(
    settings: Settings, year_from: int, year_to: int
) -> list[dict[str, Any]] | None:
    columns = table_columns(settings, HOUSEHOLD_TABLE)
    if COLUMNS.registered_on not in columns:
        return None
    sql = f"""
SELECT Year({ident(COLUMNS.registered_on)}) AS year, COUNT(*) AS household_count
FROM {ident(HOUSEHOLD_TABLE)}
WHERE {ident(COLUMNS.registered_on)} IS NOT NULL
  AND Year({ident(COLUMNS.registered_on)}) >= ?
  AND Year({ident(COLUMNS.registered_on)}) <= ?
GROUP BY Year({ident(COLUMNS.registered_on)})
"""
    rows = fetch_all(settings, sql, (year_from, year_to))
    return [
        {"year": int(row["year"]), "household_count": int(row.get("household_count") or 0)}
        for row in rows
        if row.get("year") is not None
    ]


def household_size_distribution(settings: Settings) -> list[dict[str, Any]]:
    sql = f"""
SELECT living_count, COUNT(*) AS household_count
FROM (
    SELECT h.{ident(COLUMNS.household_id)} AS household_id,
           1 + SUM(IIF(f.{ident(COLUMNS.family_class)} = {FAMILY_CLASS_LIVING}, 1, 0))
             AS living_count
    FROM {ident(HOUSEHOLD_TABLE)} AS h
    LEFT JOIN {ident(FAMILY_TABLE)} AS f
      ON h.{ident(COLUMNS.household_id)} = f.{ident(COLUMNS.household_id)}
    GROUP BY h.{ident(COLUMNS.household_id)}
) AS sized
GROUP BY living_count
"""
    rows = fetch_all(settings, sql)
    return [
        {
            "registered_people": int(row.get("living_count") or 0),
            "household_count": int(row.get("household_count") or 0),
        }
        for row in rows
    ]


def average_household_size(settings: Settings) -> float | None:
    households = household_count(settings)
    if households == 0:
        return None
    people = registered_people_count(settings)
    return people / households


def living_birth_dates(settings: Settings) -> list[date] | None:
    family_cols = table_columns(settings, FAMILY_TABLE)
    household_cols = table_columns(settings, HOUSEHOLD_TABLE)
    dates: list[date] = []
    if COLUMNS.birth_date in household_cols:
        rows = fetch_all(
            settings,
            f"SELECT {ident(COLUMNS.birth_date)} AS birth_date FROM {ident(HOUSEHOLD_TABLE)}",
        )
        dates.extend(_dates(rows))
    if COLUMNS.birth_date in family_cols:
        rows = fetch_all(
            settings,
            f"SELECT {ident(COLUMNS.birth_date)} AS birth_date FROM {ident(FAMILY_TABLE)} "
            f"WHERE {ident(COLUMNS.family_class)} = ?",
            (FAMILY_CLASS_LIVING,),
        )
        dates.extend(_dates(rows))
    if COLUMNS.birth_date not in family_cols and COLUMNS.birth_date not in household_cols:
        return None
    return dates


def deceased_rows_for_stats(settings: Settings) -> list[dict[str, Any]]:
    sql = f"""
SELECT f.{ident(COLUMNS.death_date)} AS death_date,
       f.{ident(COLUMNS.era_id)} AS era_id,
       f.{ident(COLUMNS.death_year_era)} AS death_year_era,
       f.{ident(COLUMNS.death_month)} AS death_month,
       f.{ident(COLUMNS.death_day)} AS death_day,
       f.{ident(COLUMNS.age_at_death)} AS age_at_death
FROM {ident(FAMILY_TABLE)} AS f
WHERE f.{ident(COLUMNS.family_class)} = ?
"""
    rows = fetch_all(settings, sql, (FAMILY_CLASS_DECEASED,))
    era_starts = load_era_starts(settings)
    from jiin_mcp.repositories.common import death_info

    items = []
    for row in rows:
        mapped = {
            COLUMNS.death_date: row.get("death_date"),
            COLUMNS.era_id: row.get("era_id"),
            COLUMNS.death_year_era: row.get("death_year_era"),
            COLUMNS.death_month: row.get("death_month"),
            COLUMNS.death_day: row.get("death_day"),
        }
        info = death_info(mapped, era_starts)
        items.append(
            {
                "death_date": info["death_date"],
                "death_year": info["death_year"],
                "death_month": info["death_month"],
                "death_day": info["death_day"],
                "incomplete": info["death_date_incomplete"],
                "age_at_death": row.get("age_at_death"),
            }
        )
    return items


def cemetery_overview(settings: Settings) -> dict[str, Any]:
    sql = f"""
SELECT COUNT(*) AS plot_count,
       SUM(IIF({ident(COLUMNS.household_id)} IS NOT NULL
         AND {ident(COLUMNS.household_id)} <> 0, 1, 0)) AS assigned_count,
       SUM(IIF({ident(COLUMNS.cemetery_fee)} IS NULL, 1, 0)) AS fee_unknown_count,
       SUM(IIF({ident(COLUMNS.cemetery_fee)} IS NOT NULL, {ident(COLUMNS.cemetery_fee)}, 0))
         AS fee_total_known,
       SUM(IIF({ident(COLUMNS.cemetery_area)} IS NULL, 1, 0)) AS area_unknown_count
FROM {ident(CEMETERY_TABLE)}
"""
    row = fetch_one(settings, sql) or {}
    household_sql = f"""
SELECT COUNT(*) FROM (
  SELECT {ident(COLUMNS.household_id)}
  FROM {ident(CEMETERY_TABLE)}
  WHERE {ident(COLUMNS.household_id)} IS NOT NULL AND {ident(COLUMNS.household_id)} <> 0
  GROUP BY {ident(COLUMNS.household_id)}
) AS t
"""
    multi_sql = f"""
SELECT COUNT(*) FROM (
  SELECT {ident(COLUMNS.household_id)}
  FROM {ident(CEMETERY_TABLE)}
  WHERE {ident(COLUMNS.household_id)} IS NOT NULL AND {ident(COLUMNS.household_id)} <> 0
  GROUP BY {ident(COLUMNS.household_id)}
  HAVING COUNT(*) > 1
) AS t
"""
    location_sql = f"""
SELECT c.{ident(COLUMNS.cemetery_location_id)} AS location_id,
       l.{ident(COLUMNS.cemetery_location_name)} AS location_name,
       COUNT(*) AS plot_count
FROM {ident(CEMETERY_TABLE)} AS c
LEFT JOIN {ident(CEMETERY_LOCATION_TABLE)} AS l
  ON c.{ident(COLUMNS.cemetery_location_id)} = l.{ident(COLUMNS.cemetery_location_id)}
GROUP BY c.{ident(COLUMNS.cemetery_location_id)}, l.{ident(COLUMNS.cemetery_location_name)}
"""
    fee_sql = f"""
SELECT {ident(COLUMNS.cemetery_fee)} AS management_fee, COUNT(*) AS plot_count
FROM {ident(CEMETERY_TABLE)}
GROUP BY {ident(COLUMNS.cemetery_fee)}
"""
    return {
        "plot_count": int(row.get("plot_count") or 0),
        "assigned_count": int(row.get("assigned_count") or 0),
        "fee_unknown_count": int(row.get("fee_unknown_count") or 0),
        "fee_total_known": json_amount(row.get("fee_total_known")),
        "area_unknown_count": int(row.get("area_unknown_count") or 0),
        "household_count": _count(settings, household_sql),
        "multi_plot_households": _count(settings, multi_sql),
        "by_location": [
            {
                "location_id": item.get("location_id"),
                "location_name": as_text(item.get("location_name")),
                "plot_count": int(item.get("plot_count") or 0),
            }
            for item in fetch_all(settings, location_sql)
        ],
        "by_fee": [
            {
                "management_fee": json_amount(item.get("management_fee")),
                "plot_count": int(item.get("plot_count") or 0),
            }
            for item in fetch_all(settings, fee_sql)
        ],
    }


def financial_series(
    settings: Settings,
    *,
    date_from: date | None,
    date_to: date | None,
    category_ids: tuple[int, ...] | None,
    transaction_type: str | None,
    group_by: str,
    start_month: int | None,
) -> list[dict[str, Any]]:
    clauses = ["1 = 1"]
    params: list[Any] = []
    if date_from is not None:
        clauses.append(f"t.{ident(COLUMNS.transaction_date)} >= ?")
        params.append(date_from)
    if date_to is not None:
        clauses.append(f"t.{ident(COLUMNS.transaction_date)} <= ?")
        params.append(date_to)
    if category_ids:
        placeholders = ",".join("?" for _ in category_ids)
        clauses.append(f"t.{ident(COLUMNS.transaction_category_id)} IN ({placeholders})")
        params.extend(category_ids)
    if transaction_type == "income":
        clauses.append(f"t.{ident(COLUMNS.income_amount)} IS NOT NULL")
    elif transaction_type == "expense":
        clauses.append(f"t.{ident(COLUMNS.expense_amount)} IS NOT NULL")

    if group_by == "category":
        select_key = (
            f"t.{ident(COLUMNS.transaction_category_id)} AS category_id, "
            f"c.{ident(COLUMNS.category_name)} AS category_name"
        )
        group_sql = f"t.{ident(COLUMNS.transaction_category_id)}, c.{ident(COLUMNS.category_name)}"
    elif group_by == "month":
        select_key = (
            f"Year(t.{ident(COLUMNS.transaction_date)}) AS year, "
            f"Month(t.{ident(COLUMNS.transaction_date)}) AS month"
        )
        group_sql = (
            f"Year(t.{ident(COLUMNS.transaction_date)}), Month(t.{ident(COLUMNS.transaction_date)})"
        )
    elif group_by == "fiscal_year" and start_month:
        # 会計年度は開始月が確認できた場合のみ。月が開始月未満なら前年扱い。
        year_expr = (
            f"IIF(Month(t.{ident(COLUMNS.transaction_date)}) >= {int(start_month)}, "
            f"Year(t.{ident(COLUMNS.transaction_date)}), "
            f"Year(t.{ident(COLUMNS.transaction_date)}) - 1)"
        )
        if start_month == 1:
            year_expr = f"Year(t.{ident(COLUMNS.transaction_date)})"
        select_key = f"{year_expr} AS fiscal_year"
        group_sql = year_expr
    else:
        select_key = f"Year(t.{ident(COLUMNS.transaction_date)}) AS year"
        group_sql = f"Year(t.{ident(COLUMNS.transaction_date)})"

    sql = f"""
SELECT {select_key},
       COUNT(*) AS record_count,
       SUM(t.{ident(COLUMNS.income_amount)}) AS income_total,
       SUM(t.{ident(COLUMNS.expense_amount)}) AS expense_total
FROM {ident(TRANSACTION_TABLE)} AS t
LEFT JOIN {ident(TRANSACTION_CATEGORY_TABLE)} AS c
  ON t.{ident(COLUMNS.transaction_category_id)} = c.{ident(COLUMNS.transaction_category_id)}
WHERE {" AND ".join(clauses)}
  AND t.{ident(COLUMNS.transaction_date)} IS NOT NULL
GROUP BY {group_sql}
"""
    rows = fetch_all(settings, sql, params)
    series = []
    for row in rows:
        income = json_amount(row.get("income_total"))
        expense = json_amount(row.get("expense_total"))
        item = {
            "record_count": int(row.get("record_count") or 0),
            "income_total": income,
            "expense_total": expense,
            "currency": "JPY",
        }
        if "year" in row:
            item["year"] = int(row["year"]) if row.get("year") is not None else None
        if "month" in row:
            item["month"] = int(row["month"]) if row.get("month") is not None else None
        if "fiscal_year" in row:
            item["fiscal_year"] = (
                int(row["fiscal_year"]) if row.get("fiscal_year") is not None else None
            )
        if "category_id" in row:
            item["category_id"] = row.get("category_id")
            item["category_name"] = as_text(row.get("category_name"))
        series.append(item)
    return series


def _dates(rows: list[dict[str, Any]]) -> list[date]:
    from jiin_mcp.utils.dates import as_date

    values: list[date] = []
    for row in rows:
        parsed = as_date(row.get("birth_date"))
        if parsed is not None:
            values.append(parsed)
    return values
