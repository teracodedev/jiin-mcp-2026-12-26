"""護持会費の納付状況。請求額が確認できない場合は未納と判定しない。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.mapping_check import verify_finance_mapping
from jiin_mcp.database.query import fetch_all, ident
from jiin_mcp.database.schema_mapping import COLUMNS, HOUSEHOLD_TABLE
from jiin_mcp.errors import AppError, app_error, from_database_error
from jiin_mcp.repositories import transaction_repository
from jiin_mcp.services.payment_calculator import (
    assess_payment,
    collection_rate,
    household_payment_rate,
)
from jiin_mcp.services.validation import (
    normalize_limit,
    optional_date,
    optional_int_id,
    optional_text,
    parse_cursor_id,
    require_individual_payment,
    require_membership_categories,
    require_membership_fees,
    require_statistics,
    require_unpaid_details,
)
from jiin_mcp.utils.dates import today_in_timezone
from jiin_mcp.utils.fiscal_year import fiscal_year_range
from jiin_mcp.utils.money import json_amount, json_ratio

UNPAID_STATUSES = {"unpaid", "partial"}


def get_membership_fee_status(
    settings: Settings,
    *,
    household_id: str | int,
    fiscal_year: int | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    require_membership_fees(settings)
    require_individual_payment(settings)
    household_v = optional_int_id(household_id, "household_id")
    if household_v is None:
        raise app_error("INVALID_SEARCH_CONDITION", "household_id を指定してください。")
    as_of = optional_date(as_of_date) or today_in_timezone(settings.timezone)
    start, end, year_note = _year_window(settings, fiscal_year)
    categories = require_membership_categories(settings)
    _ready(settings)
    try:
        if not transaction_repository.household_exists(settings, household_v):
            raise app_error("HOUSEHOLD_NOT_FOUND")
        paid = transaction_repository.paid_by_household(
            settings,
            household_id=household_v,
            category_ids=categories,
            date_from=start,
            date_to=end,
        )
        name = (
            transaction_repository.household_name(settings, household_v)
            if settings.member_search_enabled
            else None
        )
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    assessment = assess_payment(
        eligible=None,
        expected_amount=None,
        paid_amount=paid.get("paid_decimal") if paid.get("payment_count") else 0,
        payment_count=int(paid.get("payment_count") or 0),
        exempt=None,
        as_of=as_of if isinstance(as_of, date) else None,
        obligation_confirmed=False,
        payment_year_confirmed=False,
    )
    return {
        "household_id": str(household_v),
        "householder_name": name,
        "fiscal_year": fiscal_year,
        "fee_type": "membership",
        "eligible": None,
        "expected_amount": json_amount(assessment.expected_amount),
        "billed_amount": None,
        "paid_amount": json_amount(assessment.paid_amount),
        "outstanding_amount": json_amount(assessment.outstanding_amount),
        "overpaid_amount": json_amount(assessment.overpaid_amount),
        "currency": "JPY",
        "last_payment_date": paid.get("last_payment_date"),
        "payment_count": paid.get("payment_count"),
        "payment_status": assessment.payment_status,
        "assessment_basis": assessment.assessment_basis,
        "reason": assessment.reason,
        "as_of_date": as_of.isoformat() if isinstance(as_of, date) else None,
        "basis": "transaction_date",
        "payment_year_supported": False,
        "data_completeness": assessment.data_completeness,
        "note": year_note or "入金日で集計しています。納付対象年度のカラムは確認できていません。",
    }


def search_membership_fee_status(
    settings: Settings,
    *,
    fiscal_year: int,
    payment_status: str | None = None,
    district_id: int | None = None,
    household_id: str | int | None = None,
    as_of_date: str | None = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> dict[str, Any]:
    require_membership_fees(settings)
    require_individual_payment(settings)
    status_v = optional_text(payment_status, "payment_status")
    if status_v in UNPAID_STATUSES or status_v == "unpaid":
        require_unpaid_details(settings)
    household_v = optional_int_id(household_id, "household_id")
    district_v = optional_int_id(district_id, "district_id") if district_id is not None else None
    limit_n = normalize_limit(settings, limit)
    after_id = parse_cursor_id(cursor)
    start, end, year_note = _year_window(settings, fiscal_year)
    categories = require_membership_categories(settings)
    _ready(settings)
    try:
        items, has_more, next_cursor = _search_household_statuses(
            settings,
            household_id=household_v,
            district_id=district_v,
            after_id=after_id,
            limit=limit_n,
            status_filter=status_v,
            as_of_date=as_of_date,
            start=start,
            end=end,
            categories=categories,
        )
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    return {
        "fiscal_year": fiscal_year,
        "returned_count": len(items),
        "limit": limit_n,
        "has_more": has_more,
        "next_cursor": next_cursor,
        "households": items,
        "note": year_note
        or (
            "納付記録がない世帯と、未納が確定した世帯は区別しています。"
            "未納判定は請求額が確認できた場合に限ります。"
        ),
        "as_of_date": (
            optional_date(as_of_date) or today_in_timezone(settings.timezone)
        ).isoformat(),
        "category_ids_configured": list(categories),
        "date_from": start.isoformat() if start else None,
        "date_to": end.isoformat() if end else None,
    }


def get_membership_fee_summary(
    settings: Settings,
    *,
    fiscal_year: int | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    group_by: str | None = None,
    basis: str | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    require_membership_fees(settings)
    require_statistics(settings)
    categories = require_membership_categories(settings)
    basis_v = (basis or "transaction_date").strip()
    if basis_v not in {"transaction_date", "payment_year"}:
        raise app_error("INVALID_SEARCH_CONDITION", "basis が不正です。")
    if basis_v == "payment_year":
        raise app_error(
            "UNSUPPORTED_FIELD",
            "納付対象年度基準の集計は、対象年度カラムが確認できないため利用できません。",
        )
    start, end, year_note = _year_window(settings, fiscal_year)
    _ready(settings)
    from jiin_mcp.repositories.statistics_repository import financial_series, household_count

    try:
        series = financial_series(
            settings,
            date_from=start,
            date_to=end,
            category_ids=categories,
            transaction_type="income",
            group_by="year",
            start_month=settings.fiscal_year_start_month,
        )
        households = household_count(settings)
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    paid_total: int | None = 0
    record_count = 0
    unknown_amount = False
    for row in series:
        amount = row.get("income_total")
        if amount is None:
            unknown_amount = True
        elif isinstance(amount, int):
            paid_total = (paid_total or 0) + amount
        record_count += int(row.get("record_count") or 0)
    if unknown_amount:
        paid_total = None
    previous_total = None
    yoy_diff = None
    yoy_ratio = None
    if fiscal_year is not None and settings.fiscal_year_start_month is not None:
        prev_start, prev_end, _ = _year_window(settings, fiscal_year - 1)
        try:
            prev_series = financial_series(
                settings,
                date_from=prev_start,
                date_to=prev_end,
                category_ids=categories,
                transaction_type="income",
                group_by="year",
                start_month=settings.fiscal_year_start_month,
            )
        except DatabaseError as exc:
            raise from_database_error(exc) from None
        previous_total = 0
        prev_unknown = False
        for row in prev_series:
            amount = row.get("income_total")
            if amount is None:
                prev_unknown = True
            elif isinstance(amount, int):
                previous_total += amount
        if prev_unknown:
            previous_total = None
        from jiin_mcp.utils.money import year_over_year_difference, year_over_year_ratio

        yoy_diff = json_amount(year_over_year_difference(paid_total, previous_total))
        yoy_ratio = json_ratio(year_over_year_ratio(paid_total, previous_total))
    return {
        "fiscal_year": fiscal_year,
        "year_from": year_from,
        "year_to": year_to,
        "fee_type": "membership",
        "basis": "transaction_date",
        "group_by": group_by or "year",
        "household_count": households,
        "eligible_households": None,
        "paid_households": None,
        "partial_households": None,
        "unpaid_households": None,
        "exempt_households": None,
        "unknown_households": households,
        "expected_total": None,
        "paid_total": paid_total,
        "outstanding_total": None,
        "overpaid_total": None,
        "household_payment_rate": json_ratio(household_payment_rate(None, None)),
        "collection_rate": json_ratio(
            collection_rate(paid_total, None) if paid_total is not None else None
        ),
        "previous_paid_total": previous_total,
        "year_over_year_difference": yoy_diff,
        "year_over_year_ratio": yoy_ratio,
        "currency": "JPY",
        "record_count": record_count,
        "series": series,
        "formulas": {
            "household_payment_rate": "完納世帯数 ÷ 納付対象世帯数 × 100",
            "collection_rate": "対象年度の納付義務に充当された金額 ÷ 納付予定総額 × 100",
            "year_over_year_ratio": "当年度金額 ÷ 前年度金額 × 100",
        },
        "data_completeness": "partial",
        "as_of_date": (
            optional_date(as_of_date) or today_in_timezone(settings.timezone)
        ).isoformat(),
        "note": " ".join(
            part
            for part in (
                year_note,
                "納付対象世帯と請求額が確認できないため、"
                "完納率・収納率・未納世帯数は算出していません。"
                "paid_total は寺院管理ソフトに登録された入金の集計です。",
            )
            if part
        ),
    }


def _year_window(
    settings: Settings, fiscal_year: int | None
) -> tuple[date | None, date | None, str | None]:
    if fiscal_year is None:
        return None, None, None
    start, end = fiscal_year_range(fiscal_year, settings.fiscal_year_start_month)
    return (
        start,
        end,
        "指定年度は入金日の会計年度範囲として扱っています。納付対象年度ではありません。",
    )


def _search_household_statuses(
    settings: Settings,
    *,
    household_id: int | None,
    district_id: int | None,
    after_id: int | None,
    limit: int,
    status_filter: str | None,
    as_of_date: str | None,
    start: date | None,
    end: date | None,
    categories: tuple[int, ...],
) -> tuple[list[dict[str, Any]], bool, str | None]:
    as_of = optional_date(as_of_date) or today_in_timezone(settings.timezone)
    items: list[dict[str, Any]] = []
    scan_after = after_id
    last_examined: int | None = after_id
    while len(items) < limit:
        batch = _household_ids(settings, household_id, district_id, scan_after, limit + 1)
        if not batch:
            break
        page_ids = batch[:limit]
        paid_map = transaction_repository.paid_by_households(
            settings,
            household_ids=page_ids,
            category_ids=categories,
            date_from=start,
            date_to=end,
        )
        profiles = (
            transaction_repository.household_profiles(settings, page_ids)
            if settings.member_search_enabled
            else {}
        )
        for hid in page_ids:
            last_examined = hid
            paid = paid_map.get(hid) or {
                "paid_decimal": None,
                "payment_count": 0,
                "last_payment_date": None,
            }
            assessment = assess_payment(
                eligible=None,
                expected_amount=None,
                paid_amount=paid.get("paid_decimal") if paid.get("payment_count") else 0,
                payment_count=int(paid.get("payment_count") or 0),
                exempt=None,
                as_of=as_of if isinstance(as_of, date) else None,
                obligation_confirmed=False,
                payment_year_confirmed=False,
            )
            if status_filter and assessment.payment_status != status_filter:
                continue
            profile = profiles.get(hid) or {}
            items.append(
                {
                    "household_id": str(hid),
                    "householder_name": profile.get("name")
                    if settings.member_search_enabled
                    else None,
                    "district_id": profile.get("district_id"),
                    "expected_amount": json_amount(assessment.expected_amount),
                    "paid_amount": json_amount(assessment.paid_amount),
                    "outstanding_amount": json_amount(assessment.outstanding_amount),
                    "payment_status": assessment.payment_status,
                    "assessment_basis": assessment.assessment_basis,
                    "reason": assessment.reason,
                }
            )
            if len(items) >= limit:
                break
        scan_after = page_ids[-1]
        if len(batch) <= limit or household_id is not None:
            break
    if last_examined is None:
        return items, False, None
    remaining = _household_ids(settings, household_id, district_id, last_examined, 1)
    has_more = bool(remaining) and len(items) >= limit
    next_cursor = str(last_examined) if has_more else None
    return items, has_more, next_cursor


def _household_ids(
    settings: Settings,
    household_id: int | None,
    district_id: int | None,
    after_id: int | None,
    limit: int,
) -> list[int]:
    clauses = ["1 = 1"]
    params: list[Any] = []
    if household_id is not None:
        clauses.append(f"{ident(COLUMNS.household_id)} = ?")
        params.append(household_id)
    if district_id is not None:
        clauses.append(f"{ident(COLUMNS.district_id)} = ?")
        params.append(district_id)
    if after_id is not None:
        clauses.append(f"{ident(COLUMNS.household_id)} > ?")
        params.append(after_id)
    sql = f"""
SELECT TOP {int(limit)} {ident(COLUMNS.household_id)} AS household_id
FROM {ident(HOUSEHOLD_TABLE)}
WHERE {" AND ".join(clauses)}
ORDER BY {ident(COLUMNS.household_id)}
"""
    return [int(row["household_id"]) for row in fetch_all(settings, sql, params)]


def _ready(settings: Settings) -> None:
    try:
        verify_finance_mapping(settings)
    except AppError:
        raise
    except DatabaseError as exc:
        raise from_database_error(exc) from None
