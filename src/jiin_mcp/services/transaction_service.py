"""入出金検索。無条件の全件取得はしない。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.mapping_check import verify_finance_mapping
from jiin_mcp.errors import AppError, app_error, from_database_error
from jiin_mcp.repositories import transaction_repository
from jiin_mcp.services.validation import (
    normalize_limit,
    optional_date,
    optional_int_id,
    optional_text,
    parse_cursor_id,
    require_finance,
    require_transaction_details,
)
from jiin_mcp.utils.dates import today_in_timezone
from jiin_mcp.utils.fiscal_year import fiscal_year_for, fiscal_year_range
from jiin_mcp.utils.money import json_amount, to_decimal

TX_TYPES = {"income": "income", "expense": "expense", "入金": "income", "出金": "expense"}


def list_transaction_categories(
    settings: Settings,
    *,
    name_filter: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
) -> dict[str, Any]:
    require_finance(settings)
    needle = optional_text(name_filter, "name_filter")
    limit_n = normalize_limit(settings, limit)
    offset_n = 0 if offset is None else offset
    if offset_n < 0:
        raise app_error("INVALID_SEARCH_CONDITION", "offset が不正です。")
    _ready(settings)
    try:
        rows, total = transaction_repository.list_categories(
            settings, name_filter=needle, limit=limit_n, offset=offset_n
        )
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    membership_ids = set(settings.membership_fee_category_ids)
    cemetery_ids = set(settings.cemetery_fee_category_ids)
    categories = []
    for row in rows:
        categories.append(
            {
                **row,
                "transaction_type": None,
                "transaction_type_status": "unconfirmed",
                "membership_fee": row["category_id"] in membership_ids,
                "cemetery_fee": row["category_id"] in cemetery_ids,
            }
        )
    has_more = offset_n + len(categories) < total
    return {
        "returned_count": len(categories),
        "total": total,
        "limit": limit_n,
        "offset": offset_n,
        "has_more": has_more,
        "next_offset": offset_n + len(categories) if has_more else None,
        "categories": categories,
        "note": "費目IDは寺院ごとに異なります。集計に使うIDはサーバー設定で指定してください。",
    }


def search_transactions(
    settings: Settings,
    *,
    household_id: str | int | None = None,
    category_id: int | None = None,
    transaction_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    fiscal_year: int | None = None,
    payment_year: int | None = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> dict[str, Any]:
    require_transaction_details(settings)
    household_v = optional_int_id(household_id, "household_id")
    category_v = optional_int_id(category_id, "category_id") if category_id is not None else None
    type_v = _tx_type(transaction_type)
    start = optional_date(date_from)
    end = optional_date(date_to)
    if payment_year is not None:
        raise app_error(
            "UNSUPPORTED_FIELD",
            "納付対象年度のカラムは現在のデータベースでは確認できません。",
        )
    start, end, fiscal_note = _apply_fiscal_year(settings, fiscal_year, start, end)
    if not any([household_v, category_v, type_v, start, end, fiscal_year]):
        raise app_error("SEARCH_CONDITION_REQUIRED")
    if start and end and start > end:
        raise app_error("INVALID_DATE_RANGE")
    limit_n = normalize_limit(settings, limit)
    after_id = parse_cursor_id(cursor)
    _ready(settings)
    try:
        rows = transaction_repository.search_transactions(
            settings,
            household_id=household_v,
            category_id=category_v,
            transaction_type=type_v,
            date_from=start if isinstance(start, date) else None,
            date_to=end if isinstance(end, date) else None,
            after_id=after_id,
            limit=limit_n + 1,
            include_household=True,
        )
        summary = transaction_repository.summarize_transactions(
            settings,
            household_id=household_v,
            category_id=category_v,
            transaction_type=type_v,
            date_from=start if isinstance(start, date) else None,
            date_to=end if isinstance(end, date) else None,
        )
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    has_more = len(rows) > limit_n
    page = rows[:limit_n]
    _attach_fiscal_year(settings, page)
    return {
        "returned_count": len(page),
        "limit": limit_n,
        "has_more": has_more,
        "next_cursor": str(page[-1]["transaction_id"]) if has_more and page else None,
        "transactions": page,
        "matched_summary": summary,
        "basis": "transaction_date",
        "payment_year_supported": False,
        "fiscal_year_note": fiscal_note,
        "retrieved_on": today_in_timezone(settings.timezone).isoformat(),
        "note": "入金記録の一覧です。納付義務や未納判定は含みません。",
    }


def get_household_transactions(
    settings: Settings,
    *,
    household_id: str | int,
    category_id: int | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    fiscal_year: int | None = None,
    payment_year: int | None = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> dict[str, Any]:
    require_transaction_details(settings)
    household_v = optional_int_id(household_id, "household_id")
    if household_v is None:
        raise app_error("INVALID_SEARCH_CONDITION", "household_id を指定してください。")
    result = search_transactions(
        settings,
        household_id=household_v,
        category_id=category_id,
        date_from=date_from,
        date_to=date_to,
        fiscal_year=fiscal_year,
        payment_year=payment_year,
        limit=limit,
        cursor=cursor,
    )
    name = None
    if settings.member_search_enabled:
        try:
            name = transaction_repository.household_name(settings, household_v)
        except DatabaseError as exc:
            raise from_database_error(exc) from None
    income = result["matched_summary"]["income_total"]
    expense = result["matched_summary"]["expense_total"]
    net = None
    if income is not None or expense is not None:
        net = json_amount((to_decimal(income) or 0) - (to_decimal(expense) or 0))
    return {
        "household_id": str(household_v),
        "householder_name": name,
        "transactions": result["transactions"],
        "returned_count": result["returned_count"],
        "has_more": result["has_more"],
        "next_cursor": result["next_cursor"],
        "income_total": income,
        "expense_total": expense,
        "net_amount": net,
        "currency": "JPY",
        "matched_record_count": result["matched_summary"]["record_count"],
        "page_is_not_full_total": True,
        "note": "合計金額は条件に一致する全件の集計です。表示中のページだけの合計ではありません。",
    }


def _ready(settings: Settings) -> None:
    try:
        verify_finance_mapping(settings)
    except AppError:
        raise
    except DatabaseError as exc:
        raise from_database_error(exc) from None


def _tx_type(value: str | None) -> str | None:
    text = optional_text(value, "transaction_type")
    if text is None:
        return None
    mapped = TX_TYPES.get(text.lower()) or TX_TYPES.get(text)
    if mapped is None:
        raise app_error("INVALID_SEARCH_CONDITION", "transaction_type が不正です。")
    return mapped


def _apply_fiscal_year(
    settings: Settings,
    fiscal_year: int | None,
    start: object,
    end: object,
) -> tuple[object, object, str | None]:
    if fiscal_year is None:
        return start, end, None
    begin, finish = fiscal_year_range(fiscal_year, settings.fiscal_year_start_month)
    if start is None:
        start = begin
    if end is None:
        end = finish
    return start, end, "会計年度は入金日基準で期間に変換しています。納付対象年度ではありません。"


def _attach_fiscal_year(settings: Settings, rows: list[dict[str, Any]]) -> None:
    if settings.fiscal_year_start_month is None:
        return
    for row in rows:
        raw = row.get("transaction_date")
        if not raw:
            continue
        row["fiscal_year"] = fiscal_year_for(
            date.fromisoformat(str(raw)), settings.fiscal_year_start_month
        )
        row["fiscal_year_basis"] = "transaction_date"
