"""門徒検索。戸主と生存家族を対象にする。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.query import fetch_all, fetch_one, ident
from jiin_mcp.database.schema_mapping import (
    COLUMNS,
    FAMILY_CLASS_LIVING,
    FAMILY_ID_PREFIX,
    FAMILY_TABLE,
    HOUSEHOLD_TABLE,
    HOUSEHOLDER_ID_PREFIX,
    LEDGER_STATUS_LABELS,
)
from jiin_mcp.repositories.common import (
    address_clause,
    as_text,
    bind_text,
    load_ledger_labels,
    phone_clause,
    text_clause,
)
from jiin_mcp.utils.normalization import (
    collapse_spaces,
    like_pattern,
    nfkc,
    normalize_phone,
    strip_text,
)


def parse_member_id(member_id: str) -> tuple[str, int]:
    text = member_id.strip().upper()
    if len(text) < 2 or text[0] not in {HOUSEHOLDER_ID_PREFIX, FAMILY_ID_PREFIX}:
        raise ValueError("member_id")
    try:
        number = int(text[1:])
    except ValueError:
        raise ValueError("member_id") from None
    if number < 1:
        raise ValueError("member_id")
    return text[0], number


def format_member_id(kind: str, number: int) -> str:
    return f"{kind}{number}"


def search_members(
    settings: Settings,
    *,
    name: str | None,
    name_kana: str | None,
    member_id: str | None,
    household_id: int | None,
    address: str | None,
    phone: str | None,
    match_type: str,
    limit: int,
    offset: int,
) -> list[dict[str, Any]]:
    fold = match_type != "exact"
    clauses_h: list[str] = []
    clauses_f: list[str] = []
    params_h: list[Any] = []
    params_f: list[Any] = []

    if member_id:
        kind, number = parse_member_id(member_id)
        if kind == HOUSEHOLDER_ID_PREFIX:
            clauses_h.append(f"h.{ident(COLUMNS.household_id)} = ?")
            params_h.append(number)
            clauses_f.append("1 = 0")
        else:
            clauses_f.append(f"f.{ident(COLUMNS.family_id)} = ?")
            params_f.append(number)
            clauses_h.append("1 = 0")
    if household_id is not None:
        clauses_h.append(f"h.{ident(COLUMNS.household_id)} = ?")
        params_h.append(household_id)
        clauses_f.append(f"f.{ident(COLUMNS.household_id)} = ?")
        params_f.append(household_id)
    if name:
        clauses_h.append(text_clause(f"h.{ident(COLUMNS.name)}", match_type))
        params_h.append(bind_text(name, match_type, kana=False, fold=fold))
        clauses_f.append(text_clause(f"f.{ident(COLUMNS.name)}", match_type))
        params_f.append(bind_text(name, match_type, kana=False, fold=fold))
    if name_kana:
        clauses_h.append(text_clause(f"h.{ident(COLUMNS.name_kana)}", match_type))
        params_h.append(bind_text(name_kana, match_type, kana=True, fold=fold))
        clauses_f.append(text_clause(f"f.{ident(COLUMNS.name_kana)}", match_type))
        params_f.append(bind_text(name_kana, match_type, kana=True, fold=fold))
    if address:
        pattern = like_pattern_address(address, match_type)
        clauses_h.append(address_clause("h", match_type))
        params_h.append(pattern)
        clauses_f.append(address_clause("h", match_type))
        params_f.append(pattern)
    if phone:
        digits = collapse_spaces(normalize_phone(phone))
        pattern = digits if match_type == "exact" else like_pattern(digits, "partial")
        phone_sql = (
            f"({phone_clause('h.' + ident(COLUMNS.phone), match_type)} OR "
            f"{phone_clause('h.' + ident(COLUMNS.mobile), match_type)})"
        )
        clauses_h.append(phone_sql)
        params_h.extend([pattern, pattern])
        clauses_f.append(phone_sql)
        params_f.extend([pattern, pattern])

    where_h = " AND ".join(clauses_h) if clauses_h else "1 = 1"
    where_f = " AND ".join([f"f.{ident(COLUMNS.family_class)} = ?", *clauses_f])
    params_f = [FAMILY_CLASS_LIVING, *params_f]

    fetch_n = offset + limit + 1
    sql = f"""
SELECT TOP {int(fetch_n)} * FROM (
    SELECT
        '{HOUSEHOLDER_ID_PREFIX}' AS member_kind,
        h.{ident(COLUMNS.household_id)} AS household_id,
        h.{ident(COLUMNS.household_id)} AS person_id,
        h.{ident(COLUMNS.name)} AS person_name,
        h.{ident(COLUMNS.name_kana)} AS person_kana,
        h.{ident(COLUMNS.relationship)} AS relationship,
        h.{ident(COLUMNS.ledger_class)} AS ledger_class,
        1 AS is_householder
    FROM {ident(HOUSEHOLD_TABLE)} AS h
    WHERE {where_h}
    UNION ALL
    SELECT
        '{FAMILY_ID_PREFIX}' AS member_kind,
        f.{ident(COLUMNS.household_id)} AS household_id,
        f.{ident(COLUMNS.family_id)} AS person_id,
        f.{ident(COLUMNS.name)} AS person_name,
        f.{ident(COLUMNS.name_kana)} AS person_kana,
        f.{ident(COLUMNS.relationship)} AS relationship,
        h.{ident(COLUMNS.ledger_class)} AS ledger_class,
        0 AS is_householder
    FROM {ident(FAMILY_TABLE)} AS f
    INNER JOIN {ident(HOUSEHOLD_TABLE)} AS h
        ON f.{ident(COLUMNS.household_id)} = h.{ident(COLUMNS.household_id)}
    WHERE {where_f}
) AS members
ORDER BY household_id, is_householder DESC, person_id
"""
    rows = fetch_all(settings, sql, [*params_h, *params_f])
    labels = load_ledger_labels(settings)
    sliced = rows[offset : offset + limit + 1]
    return [_member_summary(row, labels) for row in sliced]


def like_pattern_address(address: str, match_type: str) -> str:
    if match_type == "exact":
        return collapse_spaces(strip_text(address))
    return like_pattern(collapse_spaces(nfkc(strip_text(address))), match_type)


def get_member(settings: Settings, member_id: str) -> dict[str, Any] | None:
    kind, number = parse_member_id(member_id)
    labels = load_ledger_labels(settings)
    if kind == HOUSEHOLDER_ID_PREFIX:
        sql = f"""
SELECT
    h.{ident(COLUMNS.household_id)} AS household_id,
    h.{ident(COLUMNS.name)} AS person_name,
    h.{ident(COLUMNS.name_kana)} AS person_kana,
    h.{ident(COLUMNS.relationship)} AS relationship,
    h.{ident(COLUMNS.ledger_class)} AS ledger_class,
    h.{ident(COLUMNS.postal_code)} AS postal_code,
    h.{ident(COLUMNS.address1)} AS address1,
    h.{ident(COLUMNS.address2)} AS address2,
    h.{ident(COLUMNS.address3)} AS address3,
    h.{ident(COLUMNS.phone)} AS phone,
    h.{ident(COLUMNS.mobile)} AS mobile
FROM {ident(HOUSEHOLD_TABLE)} AS h
WHERE h.{ident(COLUMNS.household_id)} = ?
"""
        row = fetch_one(settings, sql, (number,))
        if row is None:
            return None
        detail = _member_summary(
            {
                "member_kind": HOUSEHOLDER_ID_PREFIX,
                "household_id": row["household_id"],
                "person_id": row["household_id"],
                "person_name": row["person_name"],
                "person_kana": row["person_kana"],
                "relationship": row["relationship"] or "戸主",
                "ledger_class": row["ledger_class"],
                "is_householder": 1,
            },
            labels,
        )
        detail.update(_contact_from_row(row))
        return detail

    sql = f"""
SELECT
    f.{ident(COLUMNS.family_id)} AS family_id,
    f.{ident(COLUMNS.household_id)} AS household_id,
    f.{ident(COLUMNS.name)} AS person_name,
    f.{ident(COLUMNS.name_kana)} AS person_kana,
    f.{ident(COLUMNS.relationship)} AS relationship,
    f.{ident(COLUMNS.family_class)} AS family_class,
    h.{ident(COLUMNS.ledger_class)} AS ledger_class,
    h.{ident(COLUMNS.postal_code)} AS household_postal_code,
    h.{ident(COLUMNS.address1)} AS household_address1,
    h.{ident(COLUMNS.address2)} AS household_address2,
    h.{ident(COLUMNS.address3)} AS household_address3,
    h.{ident(COLUMNS.phone)} AS household_phone,
    h.{ident(COLUMNS.mobile)} AS household_mobile
FROM {ident(FAMILY_TABLE)} AS f
INNER JOIN {ident(HOUSEHOLD_TABLE)} AS h
    ON f.{ident(COLUMNS.household_id)} = h.{ident(COLUMNS.household_id)}
WHERE f.{ident(COLUMNS.family_id)} = ?
"""
    row = fetch_one(settings, sql, (number,))
    if row is None:
        return None
    family_class = row.get("family_class")
    # 生存家族の区分値は 0 なので、真偽値として扱わない。
    if family_class is None or int(family_class) != FAMILY_CLASS_LIVING:
        return None
    detail = _member_summary(
        {
            "member_kind": FAMILY_ID_PREFIX,
            "household_id": row["household_id"],
            "person_id": row["family_id"],
            "person_name": row["person_name"],
            "person_kana": row["person_kana"],
            "relationship": row["relationship"],
            "ledger_class": row["ledger_class"],
            "is_householder": 0,
        },
        labels,
    )
    family_contact = _family_address(settings, number)
    if family_contact:
        detail.update(family_contact)
        detail["contact_source"] = "family"
    else:
        detail.update(
            {
                "postal_code": as_text(row.get("household_postal_code")),
                "address": _join_address(
                    row.get("household_address1"),
                    row.get("household_address2"),
                    row.get("household_address3"),
                ),
                "phone": as_text(row.get("household_phone")),
                "mobile": as_text(row.get("household_mobile")),
                "contact_source": "household",
            }
        )
    return detail


def _family_address(settings: Settings, family_id: int) -> dict[str, Any] | None:
    from jiin_mcp.database.schema_mapping import FAMILY_ADDRESS_TABLE

    sql = f"""
SELECT
    {ident(COLUMNS.postal_code)} AS postal_code,
    {ident(COLUMNS.address1)} AS address1,
    {ident(COLUMNS.address2)} AS address2,
    {ident(COLUMNS.address3)} AS address3,
    {ident(COLUMNS.phone)} AS phone,
    {ident(COLUMNS.mobile)} AS mobile
FROM {ident(FAMILY_ADDRESS_TABLE)}
WHERE {ident(COLUMNS.family_id)} = ?
"""
    row = fetch_one(settings, sql, (family_id,))
    if row is None:
        return None
    return _contact_from_row(row)


def _contact_from_row(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "postal_code": as_text(row.get("postal_code")),
        "address": _join_address(row.get("address1"), row.get("address2"), row.get("address3")),
        "phone": as_text(row.get("phone")),
        "mobile": as_text(row.get("mobile")),
        "contact_source": "household",
    }


def _join_address(*parts: object) -> str | None:
    values = [str(part).strip() for part in parts if part is not None and str(part).strip()]
    if not values:
        return None
    return "".join(values)


def _member_summary(row: dict[str, Any], labels: dict[int, str]) -> dict[str, Any]:
    kind = str(row["member_kind"])
    person_id = int(row["person_id"])
    household_id = int(row["household_id"])
    ledger = row.get("ledger_class")
    status = None
    if ledger is not None:
        status = labels.get(int(ledger), LEDGER_STATUS_LABELS.get(int(ledger)))
    relationship = as_text(row.get("relationship"))
    is_householder = bool(row.get("is_householder"))
    if is_householder and not relationship:
        relationship = "戸主"
    return {
        "member_id": format_member_id(kind, person_id),
        "household_id": str(household_id),
        "name": as_text(row.get("person_name")),
        "name_kana": as_text(row.get("person_kana")),
        "is_householder": is_householder,
        "relationship": relationship,
        "membership_status": status,
        "life_status": "living",
    }
