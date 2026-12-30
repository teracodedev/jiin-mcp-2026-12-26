"""年忌法要検索。命日に基づく計算結果であり、予約状況は断定しない。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.mapping_check import verify_search_mapping
from jiin_mcp.errors import AppError, app_error, from_database_error
from jiin_mcp.repositories import deceased_repository
from jiin_mcp.services.memorial_calculator import (
    death_years_for_target,
    occurrence_for,
    period_label,
    schedule_for,
)
from jiin_mcp.services.validation import (
    normalize_limit,
    normalize_offset,
    optional_day,
    optional_int_id,
    optional_month,
    optional_text,
    optional_year,
    require_memorial_search,
)
from jiin_mcp.utils.dates import today_in_timezone


def search_memorial_services(
    settings: Settings,
    *,
    target_year: int,
    target_month: int | None = None,
    target_day: int | None = None,
    memorial_year: int | None = None,
    household_id: str | int | None = None,
    deceased_id: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
) -> dict[str, Any]:
    require_memorial_search(settings)
    year_v = optional_year(target_year)
    if year_v is None:
        raise app_error("INVALID_YEAR")
    month_v = optional_month(target_month)
    day_v = optional_day(target_day)
    household_v = optional_int_id(household_id, "household_id")
    deceased_v = optional_text(deceased_id, "deceased_id")
    years = settings.memorial_years
    if memorial_year is not None:
        if memorial_year not in years:
            raise app_error("INVALID_MEMORIAL_YEAR")
        years = (memorial_year,)
    if deceased_v:
        try:
            deceased_repository.parse_deceased_id(deceased_v)
        except ValueError:
            raise app_error("INVALID_SEARCH_CONDITION", "deceased_id が不正です。") from None
    limit_n = normalize_limit(settings, limit)
    offset_n = normalize_offset(settings, offset)
    mapping = death_years_for_target(year_v, years)
    death_years = sorted(set(mapping.values()))
    _ready(settings)
    try:
        rows = deceased_repository.search_deceased(
            settings,
            secular_name=None,
            secular_name_kana=None,
            dharma_name=None,
            dharma_name_kana=None,
            deceased_id=deceased_v,
            household_id=household_v,
            death_date=None,
            death_date_from=None,
            death_date_to=None,
            death_year=None,
            death_month=month_v,
            death_day=day_v,
            match_type="exact",
            limit=2000,
            offset=0,
            death_years=death_years,
        )
    except DatabaseError as exc:
        raise from_database_error(exc) from None

    today = today_in_timezone(settings.timezone)
    memorials: list[dict[str, Any]] = []
    year_to_kai = {death_year: kai for kai, death_year in mapping.items()}
    for row in rows:
        death_year = row.get("death_year")
        if death_year not in year_to_kai:
            continue
        kai = year_to_kai[int(death_year)]
        death = date.fromisoformat(row["death_date"]) if row.get("death_date") else None
        if death is not None and death > today:
            continue
        occurrence = occurrence_for(
            death, int(death_year) if death_year else None, kai, settings.memorial_leap_day
        )
        if occurrence is None or occurrence.target_year != year_v:
            continue
        if month_v is not None and death is not None and death.month != month_v:
            continue
        if day_v is not None and death is not None and death.day != day_v:
            continue
        if month_v is not None and death is None:
            continue
        item = {
            "deceased_id": row["deceased_id"],
            "secular_name": row.get("secular_name"),
            "dharma_name": row.get("dharma_name"),
            "death_date": row.get("death_date"),
            "death_year": row.get("death_year"),
            "age_at_death": row.get("age_at_death"),
            "household_id": row.get("household_id"),
            "memorial_year": occurrence.memorial_year,
            "memorial_name": occurrence.memorial_name,
            "memorial_date": occurrence.memorial_date,
            "date_status": occurrence.date_status,
            "source": "calculated",
            "reservation_status": None,
            "memorial_notice_excluded": row.get("memorial_notice_excluded"),
        }
        if settings.member_search_enabled:
            item["householder_name"] = row.get("householder_name")
        memorials.append(item)

    page = memorials[offset_n : offset_n + limit_n + 1]
    has_more = len(page) > limit_n
    sliced = page[:limit_n]
    return {
        "target_year": year_v,
        "returned_count": len(sliced),
        "limit": limit_n,
        "offset": offset_n,
        "has_more": has_more,
        "memorials": sliced,
        "note": "結果は命日に基づく年忌法要の対象者です。法要の予約や実施状況は含みません。",
    }


def get_memorial_schedule(
    settings: Settings,
    deceased_id: str,
    from_year: int | None = None,
    to_year: int | None = None,
) -> dict[str, Any]:
    require_memorial_search(settings)
    deceased_v = optional_text(deceased_id, "deceased_id")
    if not deceased_v:
        raise app_error("INVALID_SEARCH_CONDITION", "deceased_id を指定してください。")
    try:
        deceased_repository.parse_deceased_id(deceased_v)
    except ValueError:
        raise app_error("INVALID_SEARCH_CONDITION", "deceased_id が不正です。") from None
    from_v = optional_year(from_year)
    to_v = optional_year(to_year)
    if from_v and to_v and from_v > to_v:
        raise app_error("INVALID_YEAR", "年の範囲が不正です。")
    _ready(settings)
    try:
        row = deceased_repository.get_deceased(settings, deceased_v)
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    if row is None:
        raise app_error("DECEASED_NOT_FOUND")
    death = date.fromisoformat(row["death_date"]) if row.get("death_date") else None
    today = today_in_timezone(settings.timezone)
    if death is not None and death > today:
        raise app_error("INVALID_DATE", "命日が未来の日付のため年忌法要を計算できません。")
    items = schedule_for(
        death,
        row.get("death_year"),
        settings.memorial_years,
        settings.memorial_leap_day,
        from_v,
        to_v,
    )
    current_year = today.year
    schedule = [
        {
            "memorial_year": item.memorial_year,
            "memorial_name": item.memorial_name,
            "target_year": item.target_year,
            "memorial_date": item.memorial_date,
            "date_status": item.date_status,
            "period": period_label(item.target_year, current_year),
            "source": "calculated",
        }
        for item in items
    ]
    return {
        "deceased_id": row["deceased_id"],
        "secular_name": row.get("secular_name"),
        "dharma_name": row.get("dharma_name"),
        "death_date": row.get("death_date"),
        "death_year": row.get("death_year"),
        "schedule": schedule,
        "note": "一覧は命日に基づく計算結果です。実際の法要実施日ではありません。",
    }


def _ready(settings: Settings) -> None:
    try:
        verify_search_mapping(settings)
    except AppError:
        raise
    except DatabaseError as exc:
        raise from_database_error(exc) from None
