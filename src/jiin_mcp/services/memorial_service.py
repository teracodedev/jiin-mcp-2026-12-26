"""年忌法要検索。命日に基づく計算結果であり、予約状況は断定しない。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import INTERNAL_MEMORIAL_BATCH_SIZE, Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.mapping_check import verify_search_mapping
from jiin_mcp.errors import AppError, app_error, from_database_error
from jiin_mcp.repositories import deceased_repository
from jiin_mcp.services.memorial_calculator import (
    death_years_for_target,
    leap_day_review_relevant,
    occurrence_for,
    occurrence_matches_period,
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
    cursor: str | None = None,
    review_offset: int | None = None,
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
    cursor_v = optional_text(cursor, "cursor")
    offset_n = 0 if cursor_v else normalize_offset(settings, offset)
    review_offset_n = normalize_offset(settings, review_offset)
    after = _parse_cursor(cursor_v) if cursor_v else None
    # 要確認の続き取得では全体を走査し、通常ページの続きはカーソル位置から再開する。
    scan_after = None if review_offset_n > 0 else after
    mapping = death_years_for_target(year_v, years)
    death_years = sorted(set(mapping.values()))
    _ready(settings)

    today = today_in_timezone(settings.timezone)
    year_to_kai = {death_year: kai for kai, death_year in mapping.items()}
    page: list[dict[str, Any]] = []
    review_items: list[dict[str, Any]] = []
    review_count = 0
    match_index = 0
    last_key: tuple[int, int] | None = scan_after
    passed_cursor = after is None or review_offset_n > 0
    review_index = 0
    truncated = False
    incomplete_reason = None
    exhausted = False

    try:
        while True:
            rows = deceased_repository.fetch_deceased_batch(
                settings,
                batch_size=INTERNAL_MEMORIAL_BATCH_SIZE,
                deceased_id=deceased_v,
                household_id=household_v,
                death_years=death_years,
                after_household_id=None if last_key is None else last_key[0],
                after_family_id=None if last_key is None else last_key[1],
            )
            if not rows:
                exhausted = True
                break
            for row in rows:
                family_id = deceased_repository.parse_deceased_id(str(row["deceased_id"]))
                household_n = int(row["household_id"])
                last_key = (household_n, family_id)
                item, review = _evaluate_row(
                    settings,
                    row,
                    year_v,
                    month_v,
                    day_v,
                    year_to_kai,
                    today,
                )
                if review is not None:
                    review_count += 1
                    if review_index >= review_offset_n and len(review_items) < limit_n:
                        review_items.append(review)
                    review_index += 1
                if item is None:
                    continue
                if not passed_cursor:
                    if after is not None and (household_n, family_id) <= after:
                        continue
                    passed_cursor = True
                if cursor_v is None and match_index < offset_n:
                    match_index += 1
                    continue
                if len(page) <= limit_n:
                    page.append(item)
                match_index += 1
            if len(rows) < INTERNAL_MEMORIAL_BATCH_SIZE:
                exhausted = True
                break
    except DatabaseError as exc:
        raise from_database_error(exc) from None

    has_more = len(page) > limit_n
    sliced = page[:limit_n]
    if not exhausted:
        truncated = True
        incomplete_reason = "SCAN_INCOMPLETE"
        has_more = True
    next_offset = None
    next_cursor = None
    if has_more and sliced:
        last = sliced[-1]
        next_cursor = f"{last['household_id']}:{last['deceased_id']}"
        if cursor_v is None:
            next_offset = offset_n + len(sliced)
    review_has_more = review_offset_n + len(review_items) < review_count
    return {
        "target_year": year_v,
        "returned_count": len(sliced),
        "limit": limit_n,
        "offset": offset_n,
        "has_more": has_more,
        "next_offset": next_offset,
        "next_cursor": next_cursor,
        "truncated": truncated,
        "incomplete_reason": incomplete_reason,
        "needs_review_count": review_count,
        "needs_review_count_complete": after is None or review_offset_n > 0,
        "needs_review_returned_count": len(review_items),
        "needs_review_offset": review_offset_n,
        "needs_review_has_more": review_has_more,
        "needs_review_next_offset": (
            review_offset_n + len(review_items) if review_has_more else None
        ),
        "needs_review": review_items,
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


def _evaluate_row(
    settings: Settings,
    row: dict[str, Any],
    target_year: int,
    month_v: int | None,
    day_v: int | None,
    year_to_kai: dict[int, int],
    today: date,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    death_year = row.get("death_year")
    if death_year not in year_to_kai:
        return None, None
    kai = year_to_kai[int(death_year)]
    death = date.fromisoformat(row["death_date"]) if row.get("death_date") else None
    if death is not None and death > today:
        return None, None
    occurrence = occurrence_for(
        death, int(death_year) if death_year else None, kai, settings.memorial_leap_day
    )
    if occurrence is None or occurrence.target_year != target_year:
        return None, None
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

    review = None
    if leap_day_review_relevant(death, target_year, settings.memorial_leap_day, month_v, day_v):
        review = dict(item)
        if month_v is not None or day_v is not None:
            return None, review

    if month_v is None and day_v is None:
        if death is None and occurrence.date_status == "year_only":
            return item, None
        return item, None
    if death is None:
        return None, None
    if occurrence_matches_period(occurrence, month_v, day_v):
        return item, review
    return None, review


def _parse_cursor(cursor: str) -> tuple[int, int]:
    try:
        household_text, deceased_text = cursor.split(":", 1)
        household_id = int(household_text)
        family_id = deceased_repository.parse_deceased_id(deceased_text)
    except ValueError:
        raise app_error("INVALID_SEARCH_CONDITION", "cursor が不正です。") from None
    if household_id < 1:
        raise app_error("INVALID_SEARCH_CONDITION", "cursor が不正です。")
    return household_id, family_id


def _ready(settings: Settings) -> None:
    try:
        verify_search_mapping(settings)
    except AppError:
        raise
    except DatabaseError as exc:
        raise from_database_error(exc) from None
