"""過去帳検索。正本は家族テーブルの故人行。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.query import fetch_all, fetch_one, ident
from jiin_mcp.database.schema_mapping import (
    COLUMNS,
    ERA_TABLE,
    FAMILY_CLASS_DECEASED,
    FAMILY_ID_PREFIX,
    FAMILY_TABLE,
    HOUSEHOLD_TABLE,
    HOUSEHOLDER_ID_PREFIX,
)
from jiin_mcp.repositories.common import (
    as_text,
    bind_text,
    death_info,
    load_era_starts,
    text_clause,
)
from jiin_mcp.repositories.member_repository import format_member_id


def parse_deceased_id(deceased_id: str) -> int:
    text = deceased_id.strip().upper()
    if text.startswith(FAMILY_ID_PREFIX):
        text = text[1:]
    try:
        number = int(text)
    except ValueError:
        raise ValueError("deceased_id") from None
    if number < 1:
        raise ValueError("deceased_id")
    return number


def search_deceased(
    settings: Settings,
    *,
    secular_name: str | None,
    secular_name_kana: str | None,
    dharma_name: str | None,
    dharma_name_kana: str | None,
    deceased_id: str | None,
    household_id: int | None,
    death_date: date | None,
    death_date_from: date | None,
    death_date_to: date | None,
    death_year: int | None,
    death_month: int | None,
    death_day: int | None,
    match_type: str,
    limit: int,
    offset: int,
    death_years: list[int] | None = None,
) -> list[dict[str, Any]]:
    fold = match_type != "exact"
    clauses = [f"f.{ident(COLUMNS.family_class)} = ?"]
    params: list[Any] = [FAMILY_CLASS_DECEASED]
    if deceased_id:
        clauses.append(f"f.{ident(COLUMNS.family_id)} = ?")
        params.append(parse_deceased_id(deceased_id))
    if household_id is not None:
        clauses.append(f"f.{ident(COLUMNS.household_id)} = ?")
        params.append(household_id)
    if secular_name:
        clauses.append(text_clause(f"f.{ident(COLUMNS.name)}", match_type))
        params.append(bind_text(secular_name, match_type, kana=False, fold=fold))
    if secular_name_kana:
        clauses.append(text_clause(f"f.{ident(COLUMNS.name_kana)}", match_type))
        params.append(bind_text(secular_name_kana, match_type, kana=True, fold=fold))
    if dharma_name:
        clauses.append(text_clause(f"f.{ident(COLUMNS.dharma_name)}", match_type))
        params.append(bind_text(dharma_name, match_type, kana=False, fold=fold))
    if dharma_name_kana:
        clauses.append(text_clause(f"f.{ident(COLUMNS.dharma_name_kana)}", match_type))
        params.append(bind_text(dharma_name_kana, match_type, kana=True, fold=fold))
    year_expr = (
        f"IIF(f.{ident(COLUMNS.death_date)} IS NOT NULL, Year(f.{ident(COLUMNS.death_date)}), "
        f"IIF(e.{ident(COLUMNS.era_start_year)} IS NOT NULL "
        f"AND f.{ident(COLUMNS.death_year_era)} IS NOT NULL, "
        f"e.{ident(COLUMNS.era_start_year)} + f.{ident(COLUMNS.death_year_era)} - 1, NULL))"
    )
    month_expr = (
        f"IIF(f.{ident(COLUMNS.death_date)} IS NOT NULL, Month(f.{ident(COLUMNS.death_date)}), "
        f"f.{ident(COLUMNS.death_month)})"
    )
    day_expr = (
        f"IIF(f.{ident(COLUMNS.death_date)} IS NOT NULL, Day(f.{ident(COLUMNS.death_date)}), "
        f"f.{ident(COLUMNS.death_day)})"
    )
    date_expr = (
        f"IIF(f.{ident(COLUMNS.death_date)} IS NOT NULL, "
        f"DateValue(f.{ident(COLUMNS.death_date)}), NULL)"
    )
    if death_date is not None:
        clauses.append(
            f"(({date_expr} = ?) OR (f.{ident(COLUMNS.death_date)} IS NULL AND {year_expr} = ? "
            f"AND {month_expr} = ? AND {day_expr} = ?))"
        )
        params.extend([death_date, death_date.year, death_date.month, death_date.day])
    if death_date_from is not None:
        clauses.append(f"({date_expr} IS NOT NULL AND {date_expr} >= ?)")
        params.append(death_date_from)
    if death_date_to is not None:
        clauses.append(f"({date_expr} IS NOT NULL AND {date_expr} <= ?)")
        params.append(death_date_to)
    if death_year is not None:
        clauses.append(f"({year_expr} = ?)")
        params.append(death_year)
    if death_years:
        placeholders = ",".join("?" for _ in death_years)
        clauses.append(f"({year_expr} IN ({placeholders}))")
        params.extend(death_years)
    if death_month is not None:
        clauses.append(f"({month_expr} = ?)")
        params.append(death_month)
    if death_day is not None:
        clauses.append(f"({day_expr} = ?)")
        params.append(death_day)

    fetch_n = offset + limit + 1
    sql = f"""
SELECT TOP {int(fetch_n)}
    f.{ident(COLUMNS.family_id)} AS family_id,
    f.{ident(COLUMNS.household_id)} AS household_id,
    f.{ident(COLUMNS.name)} AS secular_name,
    f.{ident(COLUMNS.name_kana)} AS secular_name_kana,
    f.{ident(COLUMNS.dharma_name)} AS dharma_name,
    f.{ident(COLUMNS.dharma_name_kana)} AS dharma_name_kana,
    f.{ident(COLUMNS.death_date)} AS death_date,
    f.{ident(COLUMNS.era_id)} AS era_id,
    f.{ident(COLUMNS.death_year_era)} AS death_year_era,
    f.{ident(COLUMNS.death_month)} AS death_month_part,
    f.{ident(COLUMNS.death_day)} AS death_day_part,
    f.{ident(COLUMNS.age_at_death)} AS age_at_death,
    f.{ident(COLUMNS.age_at_death_unit)} AS age_at_death_unit,
    f.{ident(COLUMNS.relationship)} AS relationship,
    f.{ident(COLUMNS.memorial_notice_skip)} AS memorial_notice_skip,
    h.{ident(COLUMNS.name)} AS householder_name,
    h.{ident(COLUMNS.household_id)} AS householder_ledger_id
FROM ({ident(FAMILY_TABLE)} AS f
INNER JOIN {ident(HOUSEHOLD_TABLE)} AS h
    ON f.{ident(COLUMNS.household_id)} = h.{ident(COLUMNS.household_id)})
LEFT JOIN {ident(ERA_TABLE)} AS e
    ON f.{ident(COLUMNS.era_id)} = e.{ident(COLUMNS.era_master_id)}
WHERE {" AND ".join(clauses)}
ORDER BY f.{ident(COLUMNS.household_id)}, f.{ident(COLUMNS.family_id)}
"""
    raw_rows = fetch_all(settings, sql, params)
    era_starts = load_era_starts(settings)
    converted = [_to_deceased(row, era_starts) for row in raw_rows]
    return converted[offset : offset + limit + 1]


def get_deceased(settings: Settings, deceased_id: str) -> dict[str, Any] | None:
    number = parse_deceased_id(deceased_id)
    sql = f"""
SELECT
    f.{ident(COLUMNS.family_id)} AS family_id,
    f.{ident(COLUMNS.household_id)} AS household_id,
    f.{ident(COLUMNS.name)} AS secular_name,
    f.{ident(COLUMNS.name_kana)} AS secular_name_kana,
    f.{ident(COLUMNS.dharma_name)} AS dharma_name,
    f.{ident(COLUMNS.dharma_name_kana)} AS dharma_name_kana,
    f.{ident(COLUMNS.death_date)} AS death_date,
    f.{ident(COLUMNS.era_id)} AS era_id,
    f.{ident(COLUMNS.death_year_era)} AS death_year_era,
    f.{ident(COLUMNS.death_month)} AS death_month_part,
    f.{ident(COLUMNS.death_day)} AS death_day_part,
    f.{ident(COLUMNS.age_at_death)} AS age_at_death,
    f.{ident(COLUMNS.age_at_death_unit)} AS age_at_death_unit,
    f.{ident(COLUMNS.relationship)} AS relationship,
    f.{ident(COLUMNS.memorial_notice_skip)} AS memorial_notice_skip,
    f.{ident(COLUMNS.family_class)} AS family_class,
    h.{ident(COLUMNS.name)} AS householder_name
FROM {ident(FAMILY_TABLE)} AS f
INNER JOIN {ident(HOUSEHOLD_TABLE)} AS h
    ON f.{ident(COLUMNS.household_id)} = h.{ident(COLUMNS.household_id)}
WHERE f.{ident(COLUMNS.family_id)} = ?
"""
    row = fetch_one(settings, sql, (number,))
    if row is None or int(row.get("family_class") or -1) != FAMILY_CLASS_DECEASED:
        return None
    return _to_deceased(row, load_era_starts(settings), detail=True)


def _to_deceased(
    row: dict[str, Any], era_starts: dict[int, int], detail: bool = False
) -> dict[str, Any]:
    mapped = {
        COLUMNS.death_date: row.get("death_date"),
        COLUMNS.era_id: row.get("era_id"),
        COLUMNS.death_year_era: row.get("death_year_era"),
        COLUMNS.death_month: row.get("death_month_part"),
        COLUMNS.death_day: row.get("death_day_part"),
    }
    info = death_info(mapped, era_starts)
    family_id = int(row["family_id"])
    household_id = int(row["household_id"])
    item = {
        "deceased_id": format_member_id(FAMILY_ID_PREFIX, family_id),
        "kakocho_id": format_member_id(FAMILY_ID_PREFIX, family_id),
        "household_id": str(household_id),
        "secular_name": as_text(row.get("secular_name")),
        "dharma_name": as_text(row.get("dharma_name")),
        "death_date": info["death_date"],
        "death_year": info["death_year"],
        "age_at_death": row.get("age_at_death"),
        "age_at_death_unit": as_text(row.get("age_at_death_unit")),
        "relationship": as_text(row.get("relationship")),
        "memorial_notice_excluded": bool(row.get("memorial_notice_skip")),
        "death_date_incomplete": info["death_date_incomplete"],
        "death_month": info["death_month"],
        "death_day": info["death_day"],
        "householder_name": as_text(row.get("householder_name")),
    }
    if detail:
        item.update(
            {
                "secular_name_kana": as_text(row.get("secular_name_kana")),
                "dharma_name_kana": as_text(row.get("dharma_name_kana")),
                "householder_id": format_member_id(HOUSEHOLDER_ID_PREFIX, household_id),
                "householder_name": as_text(row.get("householder_name")),
            }
        )
    return item
