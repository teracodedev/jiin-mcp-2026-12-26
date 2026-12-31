"""墓地検索。区画番号と墓地IDは混同しない。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.mapping_check import verify_cemetery_mapping
from jiin_mcp.errors import AppError, app_error, from_database_error
from jiin_mcp.repositories import cemetery_repository
from jiin_mcp.services.validation import (
    normalize_limit,
    optional_int_id,
    optional_text,
    parse_cursor_id,
    require_cemetery,
)
from jiin_mcp.utils.money import json_amount


def search_cemetery_plots(
    settings: Settings,
    *,
    cemetery_id: str | int | None = None,
    household_id: str | int | None = None,
    location_id: int | None = None,
    location_name: str | None = None,
    plot_name: str | None = None,
    plot_number: str | None = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> dict[str, Any]:
    require_cemetery(settings)
    cemetery_v = optional_int_id(cemetery_id, "cemetery_id")
    household_v = optional_int_id(household_id, "household_id")
    location_v = optional_int_id(location_id, "location_id") if location_id is not None else None
    location_name_v = optional_text(location_name, "location_name")
    plot_name_v = optional_text(plot_name, "plot_name")
    plot_number_v = optional_text(plot_number, "plot_number")
    if not any([cemetery_v, household_v, location_v, location_name_v, plot_name_v, plot_number_v]):
        raise app_error("SEARCH_CONDITION_REQUIRED")
    limit_n = normalize_limit(settings, limit)
    after_id = parse_cursor_id(cursor)
    _ready(settings)
    try:
        rows = cemetery_repository.search_plots(
            settings,
            cemetery_id=cemetery_v,
            household_id=household_v,
            location_id=location_v,
            location_name=location_name_v,
            plot_name=plot_name_v,
            plot_number=plot_number_v,
            after_id=after_id,
            limit=limit_n + 1,
        )
        unit = cemetery_repository.area_unit(settings)
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    has_more = len(rows) > limit_n
    page = [_public_plot(settings, row, unit, detail=False) for row in rows[:limit_n]]
    return {
        "returned_count": len(page),
        "limit": limit_n,
        "has_more": has_more,
        "next_cursor": str(page[-1]["cemetery_id"]) if has_more and page else None,
        "plots": page,
        "note": (
            "墓地IDは内部識別子です。区画番号の管理方法は未確認のため plot_number は返しません。"
        ),
    }


def get_cemetery_plot(settings: Settings, cemetery_id: str | int) -> dict[str, Any]:
    require_cemetery(settings)
    cemetery_v = optional_int_id(cemetery_id, "cemetery_id")
    if cemetery_v is None:
        raise app_error("INVALID_SEARCH_CONDITION", "cemetery_id を指定してください。")
    _ready(settings)
    try:
        row = cemetery_repository.get_plot(settings, cemetery_v)
        unit = cemetery_repository.area_unit(settings)
        name = None
        if row and row.get("household_id") and settings.member_search_enabled:
            name = cemetery_repository.household_name(settings, int(row["household_id"]))
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    if row is None:
        raise app_error("CEMETERY_NOT_FOUND")
    result = _public_plot(settings, row, unit, detail=True)
    result["householder_name"] = name
    result["area_unit"] = unit
    result["dimension_unit"] = None
    result["usage_status"] = None
    result["usage_status_note"] = "使用中・返還済み・未使用を区別する項目は確認できていません。"
    return result


def _public_plot(
    settings: Settings, row: dict[str, Any], unit: str | None, *, detail: bool
) -> dict[str, Any]:
    item = {
        "cemetery_id": row["cemetery_id"],
        "household_id": row.get("household_id"),
        "location_id": row.get("location_id"),
        "location_name": row.get("location_name"),
        "plot_name": row.get("plot_name"),
        "location_aux": row.get("location_aux"),
        "plot_number": None,
        "usage_status": None,
        "area": row.get("area") if unit else None,
        "area_unit": unit,
        "area_status": "unconfirmed" if row.get("area") is None or not unit else "confirmed",
    }
    if settings.cemetery_fees_enabled:
        item["management_fee"] = json_amount(row.get("management_fee"))
        item["management_fee_note"] = "現在の管理費設定値です。過去の請求額とは限りません。"
    if detail:
        item["height"] = row.get("height")
        item["width"] = row.get("width")
        item["dimension_unit"] = None
    if not settings.member_search_enabled:
        item["user_name"] = None
    return item


def _ready(settings: Settings) -> None:
    try:
        verify_cemetery_mapping(settings)
    except AppError:
        raise
    except DatabaseError as exc:
        raise from_database_error(exc) from None
