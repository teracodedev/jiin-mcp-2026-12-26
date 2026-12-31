"""墓地情報の読み取り。備考欄は取得しない。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.query import fetch_all, fetch_one, ident, table_columns
from jiin_mcp.database.schema_mapping import (
    CEMETERY_LOCATION_TABLE,
    CEMETERY_TABLE,
    COLUMNS,
    CONTROL_TABLE,
    HOUSEHOLD_TABLE,
)
from jiin_mcp.repositories.common import as_text
from jiin_mcp.utils.normalization import like_pattern


def search_plots(
    settings: Settings,
    *,
    cemetery_id: int | None,
    household_id: int | None,
    location_id: int | None,
    location_name: str | None,
    plot_name: str | None,
    plot_number: str | None,
    after_id: int | None,
    limit: int,
) -> list[dict[str, Any]]:
    clauses = ["1 = 1"]
    params: list[Any] = []
    if cemetery_id is not None:
        clauses.append(f"c.{ident(COLUMNS.cemetery_id)} = ?")
        params.append(cemetery_id)
    if household_id is not None:
        clauses.append(f"c.{ident(COLUMNS.household_id)} = ?")
        params.append(household_id)
    if location_id is not None:
        clauses.append(f"c.{ident(COLUMNS.cemetery_location_id)} = ?")
        params.append(location_id)
    if location_name:
        clauses.append(f"l.{ident(COLUMNS.cemetery_location_name)} LIKE ?")
        params.append(like_pattern(location_name, "partial"))
    if plot_name:
        clauses.append(f"c.{ident(COLUMNS.cemetery_plot_name)} LIKE ?")
        params.append(like_pattern(plot_name, "partial"))
    if plot_number:
        clauses.append(
            f"(c.{ident(COLUMNS.cemetery_plot_name)} LIKE ? OR "
            f"c.{ident(COLUMNS.cemetery_location_aux)} LIKE ?)"
        )
        pattern = like_pattern(plot_number, "partial")
        params.extend([pattern, pattern])
    if after_id is not None:
        clauses.append(f"c.{ident(COLUMNS.cemetery_id)} > ?")
        params.append(after_id)
    sql = f"""
SELECT TOP {int(limit)}
    c.{ident(COLUMNS.cemetery_id)} AS cemetery_id,
    c.{ident(COLUMNS.household_id)} AS household_id,
    c.{ident(COLUMNS.cemetery_location_id)} AS location_id,
    l.{ident(COLUMNS.cemetery_location_name)} AS location_name,
    c.{ident(COLUMNS.cemetery_plot_name)} AS plot_name,
    c.{ident(COLUMNS.cemetery_location_aux)} AS location_aux,
    c.{ident(COLUMNS.cemetery_fee)} AS management_fee,
    c.{ident(COLUMNS.cemetery_area)} AS area,
    c.{ident(COLUMNS.cemetery_height)} AS height,
    c.{ident(COLUMNS.cemetery_width)} AS width
FROM ({ident(CEMETERY_TABLE)} AS c
LEFT JOIN {ident(CEMETERY_LOCATION_TABLE)} AS l
    ON c.{ident(COLUMNS.cemetery_location_id)} = l.{ident(COLUMNS.cemetery_location_id)})
WHERE {" AND ".join(clauses)}
ORDER BY c.{ident(COLUMNS.cemetery_id)}
"""
    return [_plot(row) for row in fetch_all(settings, sql, params)]


def get_plot(settings: Settings, cemetery_id: int) -> dict[str, Any] | None:
    rows = search_plots(
        settings,
        cemetery_id=cemetery_id,
        household_id=None,
        location_id=None,
        location_name=None,
        plot_name=None,
        plot_number=None,
        after_id=None,
        limit=1,
    )
    return rows[0] if rows else None


def plots_for_household(settings: Settings, household_id: int) -> list[dict[str, Any]]:
    plots: list[dict[str, Any]] = []
    after_id: int | None = None
    while True:
        batch = search_plots(
            settings,
            cemetery_id=None,
            household_id=household_id,
            location_id=None,
            location_name=None,
            plot_name=None,
            plot_number=None,
            after_id=after_id,
            limit=50,
        )
        if not batch:
            break
        plots.extend(batch)
        if len(batch) < 50:
            break
        after_id = int(batch[-1]["cemetery_id"])
    return plots


def household_ids_with_plots(settings: Settings, *, after_id: int | None, limit: int) -> list[int]:
    clauses = [
        f"{ident(COLUMNS.household_id)} IS NOT NULL",
        f"{ident(COLUMNS.household_id)} <> 0",
    ]
    params: list[Any] = []
    if after_id is not None:
        clauses.append(f"{ident(COLUMNS.household_id)} > ?")
        params.append(after_id)
    sql = f"""
SELECT DISTINCT TOP {int(limit)} {ident(COLUMNS.household_id)} AS household_id
FROM {ident(CEMETERY_TABLE)}
WHERE {" AND ".join(clauses)}
ORDER BY {ident(COLUMNS.household_id)}
"""
    return [int(row["household_id"]) for row in fetch_all(settings, sql, params)]


def household_name(settings: Settings, household_id: int) -> str | None:
    sql = (
        f"SELECT {ident(COLUMNS.name)} AS name FROM {ident(HOUSEHOLD_TABLE)} "
        f"WHERE {ident(COLUMNS.household_id)} = ?"
    )
    row = fetch_one(settings, sql, (household_id,))
    return as_text(row.get("name")) if row else None


def area_unit(settings: Settings) -> str | None:
    try:
        columns = table_columns(settings, CONTROL_TABLE)
    except Exception:
        return None
    if COLUMNS.cemetery_area_unit not in columns:
        return None
    sql = f"SELECT TOP 1 {ident(COLUMNS.cemetery_area_unit)} AS unit FROM {ident(CONTROL_TABLE)}"
    row = fetch_one(settings, sql)
    return as_text(row.get("unit")) if row else None


def _plot(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "cemetery_id": int(row["cemetery_id"]),
        "household_id": str(int(row["household_id"]))
        if row.get("household_id") is not None
        else None,
        "location_id": row.get("location_id"),
        "location_name": as_text(row.get("location_name")),
        "plot_name": as_text(row.get("plot_name")),
        "location_aux": as_text(row.get("location_aux")),
        "plot_number": None,
        "plot_number_status": "unconfirmed",
        "management_fee": row.get("management_fee"),
        "area": row.get("area"),
        "height": row.get("height"),
        "width": row.get("width"),
        "usage_status": None,
        "user_name": None,
    }
