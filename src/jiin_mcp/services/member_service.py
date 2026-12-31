"""門徒・世帯検索の業務処理。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.mapping_check import verify_search_mapping
from jiin_mcp.errors import AppError, app_error, from_database_error
from jiin_mcp.repositories import household_repository, member_repository
from jiin_mcp.services.validation import (
    normalize_limit,
    normalize_match_type,
    normalize_offset,
    optional_int_id,
    optional_text,
    require_contact_permission,
    require_deceased_search,
    require_member_search,
)
from jiin_mcp.utils.normalization import collapse_spaces, normalize_phone


def search_members(
    settings: Settings,
    *,
    name: str | None = None,
    name_kana: str | None = None,
    member_id: str | None = None,
    household_id: str | int | None = None,
    address: str | None = None,
    phone: str | None = None,
    match_type: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
) -> dict[str, Any]:
    require_member_search(settings)
    name_v = optional_text(name, "name")
    kana_v = optional_text(name_kana, "name_kana")
    member_v = optional_text(member_id, "member_id")
    household_v = optional_int_id(household_id, "household_id")
    address_v = optional_text(address, "address")
    phone_v = optional_text(phone, "phone")
    if not any([name_v, kana_v, member_v, household_v, address_v, phone_v]):
        raise app_error("SEARCH_CONDITION_REQUIRED")
    if (address_v or phone_v) and not settings.allow_contact_details:
        raise app_error("CONTACT_ACCESS_DENIED")
    if phone_v and not collapse_spaces(normalize_phone(phone_v)):
        raise app_error("INVALID_SEARCH_CONDITION", "phone が不正です。")
    match = normalize_match_type(match_type)
    limit_n = normalize_limit(settings, limit)
    offset_n = normalize_offset(settings, offset)
    if member_v:
        try:
            member_repository.parse_member_id(member_v)
        except ValueError:
            raise app_error("INVALID_SEARCH_CONDITION", "member_id が不正です。") from None
    _ready(settings)
    try:
        rows = member_repository.search_members(
            settings,
            name=name_v,
            name_kana=kana_v,
            member_id=member_v,
            household_id=household_v,
            address=address_v,
            phone=phone_v,
            match_type=match,
            limit=limit_n,
            offset=offset_n,
        )
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    has_more = len(rows) > limit_n
    members = [_public_member_summary(row) for row in rows[:limit_n]]
    return {
        "returned_count": len(members),
        "limit": limit_n,
        "offset": offset_n,
        "has_more": has_more,
        "members": members,
    }


def get_member(
    settings: Settings, member_id: str, include_contact_details: bool = False
) -> dict[str, Any]:
    require_member_search(settings)
    member_v = optional_text(member_id, "member_id")
    if not member_v:
        raise app_error("INVALID_SEARCH_CONDITION", "member_id を指定してください。")
    try:
        member_repository.parse_member_id(member_v)
    except ValueError:
        raise app_error("INVALID_SEARCH_CONDITION", "member_id が不正です。") from None
    include_contact = require_contact_permission(settings, include_contact_details)
    _ready(settings)
    try:
        row = member_repository.get_member(settings, member_v, include_contact=include_contact)
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    if row is None:
        raise app_error("MEMBER_NOT_FOUND")
    result = _public_member_summary(row)
    if include_contact:
        result.update(
            {
                "postal_code": row.get("postal_code"),
                "address": row.get("address"),
                "phone": row.get("phone"),
                "mobile": row.get("mobile"),
                "contact_source": row.get("contact_source"),
                "address_source": row.get("address_source"),
                "phone_source": row.get("phone_source"),
            }
        )
    return result


def get_household(
    settings: Settings,
    household_id: str | int,
    include_contact_details: bool = False,
) -> dict[str, Any]:
    require_member_search(settings)
    household_v = optional_int_id(household_id, "household_id")
    if household_v is None:
        raise app_error("INVALID_SEARCH_CONDITION", "household_id を指定してください。")
    include_contact = require_contact_permission(settings, include_contact_details)
    _ready(settings)
    try:
        row = household_repository.get_household(
            settings, household_v, include_contact=include_contact
        )
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    if row is None:
        raise app_error("HOUSEHOLD_NOT_FOUND")
    result = {
        "household_id": row["household_id"],
        "householder_id": row["householder_id"],
        "householder_name": row["householder_name"],
        "householder_name_kana": row["householder_name_kana"],
        "household_type": row["household_type"],
        "membership_status": row["membership_status"],
        "family_count": row["family_count"],
    }
    if include_contact:
        result.update(
            {
                "postal_code": row.get("postal_code"),
                "address": row.get("address"),
                "phone": row.get("phone"),
                "mobile": row.get("mobile"),
            }
        )
    return result


def list_household_members(
    settings: Settings,
    household_id: str | int,
    include_deceased: bool = False,
    limit: int | None = None,
    offset: int | None = None,
) -> dict[str, Any]:
    require_member_search(settings)
    if include_deceased:
        require_deceased_search(settings)
    household_v = optional_int_id(household_id, "household_id")
    if household_v is None:
        raise app_error("INVALID_SEARCH_CONDITION", "household_id を指定してください。")
    limit_n = normalize_limit(settings, limit)
    offset_n = normalize_offset(settings, offset)
    _ready(settings)
    try:
        rows = household_repository.list_household_members(
            settings,
            household_v,
            include_deceased=include_deceased,
            limit=limit_n,
            offset=offset_n,
        )
    except DatabaseError as exc:
        raise from_database_error(exc) from None
    if rows is None:
        raise app_error("HOUSEHOLD_NOT_FOUND")
    has_more = len(rows) > limit_n
    members = rows[:limit_n]
    return {
        "household_id": str(household_v),
        "returned_count": len(members),
        "limit": limit_n,
        "offset": offset_n,
        "has_more": has_more,
        "members": members,
    }


def _ready(settings: Settings) -> None:
    try:
        verify_search_mapping(settings)
    except AppError:
        raise
    except DatabaseError as exc:
        raise from_database_error(exc) from None


def _public_member_summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "member_id": row["member_id"],
        "household_id": row["household_id"],
        "name": row.get("name"),
        "name_kana": row.get("name_kana"),
        "is_householder": row.get("is_householder"),
        "relationship": row.get("relationship"),
        "membership_status": row.get("membership_status"),
    }
