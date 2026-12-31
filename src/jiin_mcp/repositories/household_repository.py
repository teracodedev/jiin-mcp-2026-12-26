"""世帯と家族構成の取得。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.query import fetch_all, fetch_one, ident
from jiin_mcp.database.schema_mapping import (
    COLUMNS,
    FAMILY_CLASS_DECEASED,
    FAMILY_CLASS_LIVING,
    FAMILY_ID_PREFIX,
    FAMILY_TABLE,
    HOUSEHOLD_TABLE,
    HOUSEHOLDER_ID_PREFIX,
    LEDGER_STATUS_LABELS,
)
from jiin_mcp.repositories.common import as_text, load_ledger_labels
from jiin_mcp.repositories.member_repository import format_member_id


def get_household(
    settings: Settings, household_id: int, *, include_contact: bool = False
) -> dict[str, Any] | None:
    contact_sql = ""
    if include_contact:
        contact_sql = f""",
    h.{ident(COLUMNS.postal_code)} AS postal_code,
    h.{ident(COLUMNS.address1)} AS address1,
    h.{ident(COLUMNS.address2)} AS address2,
    h.{ident(COLUMNS.address3)} AS address3,
    h.{ident(COLUMNS.phone)} AS phone,
    h.{ident(COLUMNS.mobile)} AS mobile"""
    sql = f"""
SELECT
    h.{ident(COLUMNS.household_id)} AS household_id,
    h.{ident(COLUMNS.name)} AS householder_name,
    h.{ident(COLUMNS.name_kana)} AS householder_kana,
    h.{ident(COLUMNS.ledger_class)} AS ledger_class{contact_sql}
FROM {ident(HOUSEHOLD_TABLE)} AS h
WHERE h.{ident(COLUMNS.household_id)} = ?
"""
    row = fetch_one(settings, sql, (household_id,))
    if row is None:
        return None
    labels = load_ledger_labels(settings)
    ledger = row.get("ledger_class")
    status = None
    if ledger is not None:
        status = labels.get(int(ledger), LEDGER_STATUS_LABELS.get(int(ledger)))
    living = _count_family(settings, household_id, FAMILY_CLASS_LIVING)
    deceased = _count_family(settings, household_id, FAMILY_CLASS_DECEASED)
    result = {
        "household_id": str(int(row["household_id"])),
        "householder_id": format_member_id(HOUSEHOLDER_ID_PREFIX, int(row["household_id"])),
        "householder_name": as_text(row.get("householder_name")),
        "householder_name_kana": as_text(row.get("householder_kana")),
        "household_type": status,
        "membership_status": status,
        "family_count": living + 1,
        "deceased_count": deceased,
    }
    if include_contact:
        address_parts = [
            str(part).strip()
            for part in (row.get("address1"), row.get("address2"), row.get("address3"))
            if part is not None and str(part).strip()
        ]
        result.update(
            {
                "postal_code": as_text(row.get("postal_code")),
                "address": "".join(address_parts) if address_parts else None,
                "phone": as_text(row.get("phone")),
                "mobile": as_text(row.get("mobile")),
            }
        )
    return result


def list_household_members(
    settings: Settings,
    household_id: int,
    *,
    include_deceased: bool,
    limit: int,
    offset: int,
) -> list[dict[str, Any]] | None:
    household = get_household(settings, household_id, include_contact=False)
    if household is None:
        return None
    members: list[dict[str, Any]] = [
        {
            "member_id": household["householder_id"],
            "name": household["householder_name"],
            "name_kana": household["householder_name_kana"],
            "relationship": "戸主",
            "is_householder": True,
            "life_status": "unknown",
        }
    ]
    classes = [FAMILY_CLASS_LIVING]
    if include_deceased:
        classes.append(FAMILY_CLASS_DECEASED)
    placeholders = ",".join("?" for _ in classes)
    sql = f"""
SELECT
    f.{ident(COLUMNS.family_id)} AS family_id,
    f.{ident(COLUMNS.name)} AS person_name,
    f.{ident(COLUMNS.name_kana)} AS person_kana,
    f.{ident(COLUMNS.relationship)} AS relationship,
    f.{ident(COLUMNS.family_class)} AS family_class
FROM {ident(FAMILY_TABLE)} AS f
WHERE f.{ident(COLUMNS.household_id)} = ?
  AND f.{ident(COLUMNS.family_class)} IN ({placeholders})
ORDER BY f.{ident(COLUMNS.family_class)}, f.{ident(COLUMNS.family_id)}
"""
    rows = fetch_all(settings, sql, (household_id, *classes))
    for row in rows:
        family_class_raw = row.get("family_class")
        if family_class_raw is None:
            continue
        family_class = int(family_class_raw)
        members.append(
            {
                "member_id": format_member_id(FAMILY_ID_PREFIX, int(row["family_id"])),
                "name": as_text(row.get("person_name")),
                "name_kana": as_text(row.get("person_kana")),
                "relationship": as_text(row.get("relationship")),
                "is_householder": False,
                "life_status": "deceased" if family_class == FAMILY_CLASS_DECEASED else "living",
            }
        )
    return members[offset : offset + limit + 1]


def _count_family(settings: Settings, household_id: int, family_class: int) -> int:
    sql = f"""
SELECT COUNT(*) AS cnt
FROM {ident(FAMILY_TABLE)}
WHERE {ident(COLUMNS.household_id)} = ?
  AND {ident(COLUMNS.family_class)} = ?
"""
    row = fetch_one(settings, sql, (household_id, family_class))
    if row is None:
        return 0
    return int(row.get("cnt") or 0)
