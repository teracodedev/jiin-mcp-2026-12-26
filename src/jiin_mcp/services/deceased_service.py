"""過去帳検索の業務処理。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.mapping_check import verify_search_mapping
from jiin_mcp.errors import AppError, app_error, from_database_error
from jiin_mcp.repositories import deceased_repository
from jiin_mcp.services.validation import (
    normalize_limit,
    normalize_match_type,
    normalize_offset,
    optional_date,
    optional_day,
    optional_int_id,
    optional_month,
    optional_text,
    optional_year,
    require_deceased_search,
)


def search_deceased(
    settings: Settings,
    *,
    secular_name: str | None = None,
    secular_name_kana: str | None = None,
    dharma_name: str | None = None,
    dharma_name_kana: str | None = None,
    deceased_id: str | None = None,
    household_id: str | int | None = None,
    death_date: str | None = None,
    death_date_from: str | None = None,
    death_date_to: str | None = None,
    death_year: int | None = None,
    death_month: int | None = None,
    death_day: int | None = None,
    match_type: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
) -> dict[str, Any]:
    require_deceased_search(settings)
    secular_v = optional_text(secular_name, "secular_name")
    secular_kana_v = optional_text(secular_name_kana, "secular_name_kana")
    dharma_v = optional_text(dharma_name, "dharma_name")
    dharma_kana_v = optional_text(dharma_name_kana, "dharma_name_kana")
    deceased_v = optional_text(deceased_id, "deceased_id")
    household_v = optional_int_id(household_id, "household_id")
    death_date_v = optional_date(death_date)
    death_from_v = optional_date(death_date_from)
    death_to_v = optional_date(death_date_to)
    year_v = optional_year(death_year)
    month_v = optional_month(death_month)
    day_v = optional_day(death_day)
    if not any(
        [
            secular_v,
            secular_kana_v,
            dharma_v,
            dharma_kana_v,
            deceased_v,
            household_v,
            death_date_v,
            death_from_v,
            death_to_v,
            year_v,
            month_v,
            day_v,
        ]
    ):
        raise app_error("SEARCH_CONDITION_REQUIRED")
    if death_from_v and death_to_v and death_from_v > death_to_v:
        raise app_error("INVALID_DATE", "命日の検索期間が不正です。")
    if deceased_v:
        try:
            deceased_repository.parse_deceased_id(deceased_v)
        except ValueError:
            raise app_error("INVALID_SEARCH_CONDITION", "deceased_id が不正です。") from None
    match = normalize_match_type(match_type)
    limit_n = normalize_limit(settings, limit)
    offset_n = normalize_offset(settings, offset)
    _ready(settings)
    try:
        rows = deceased_repository.search_deceased(
            settings,
            secular_name=secular_v,
            secular_name_kana=secular_kana_v,
            dharma_name=dharma_v,
            dharma_name_kana=dharma_kana_v,
            deceased_id=deceased_v,
            household_id=household_v,
            death_date=death_date_v if isinstance(death_date_v, date) else None,
            death_date_from=death_from_v if isinstance(death_from_v, date) else None,
            death_date_to=death_to_v if isinstance(death_to_v, date) else None,
            death_year=year_v,
            death_month=month_v,
            death_day=day_v,
            match_type=match,
            limit=limit_n,
            offset=offset_n,
        )
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    has_more = len(rows) > limit_n
    items = [_public_deceased_summary(row) for row in rows[:limit_n]]
    return {
        "returned_count": len(items),
        "limit": limit_n,
        "offset": offset_n,
        "has_more": has_more,
        "deceased": items,
    }


def get_deceased(settings: Settings, deceased_id: str) -> dict[str, Any]:
    require_deceased_search(settings)
    deceased_v = optional_text(deceased_id, "deceased_id")
    if not deceased_v:
        raise app_error("INVALID_SEARCH_CONDITION", "deceased_id を指定してください。")
    try:
        deceased_repository.parse_deceased_id(deceased_v)
    except ValueError:
        raise app_error("INVALID_SEARCH_CONDITION", "deceased_id が不正です。") from None
    _ready(settings)
    try:
        row = deceased_repository.get_deceased(settings, deceased_v)
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    if row is None:
        raise app_error("DECEASED_NOT_FOUND")
    result = _public_deceased_summary(row)
    result.update(
        {
            "secular_name_kana": row.get("secular_name_kana"),
            "dharma_name_kana": row.get("dharma_name_kana"),
            "householder_id": row.get("householder_id"),
        }
    )
    if settings.member_search_enabled:
        result["householder_name"] = row.get("householder_name")
    return result


def _ready(settings: Settings) -> None:
    try:
        verify_search_mapping(settings)
    except AppError:
        raise
    except DatabaseError as exc:
        raise from_database_error(exc) from None


def _public_deceased_summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "deceased_id": row["deceased_id"],
        "kakocho_id": row.get("kakocho_id"),
        "household_id": row.get("household_id"),
        "secular_name": row.get("secular_name"),
        "dharma_name": row.get("dharma_name"),
        "death_date": row.get("death_date"),
        "death_year": row.get("death_year"),
        "age_at_death": row.get("age_at_death"),
        "age_at_death_unit": row.get("age_at_death_unit"),
        "relationship": row.get("relationship"),
        "death_date_incomplete": row.get("death_date_incomplete"),
    }
