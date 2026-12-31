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
    address_or_postal_clause,
    as_text,
    bind_text,
    family_address_match_sql,
    family_has_address_sql,
    family_has_phone_sql,
    family_phone_match_sql,
    load_ledger_labels,
    phone_clause,
    text_clause,
)
from jiin_mcp.utils.normalization import (
    collapse_spaces,
    like_pattern,
    nfkc,
    normalize_phone,
    normalize_postal_code,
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
        address_pattern = like_pattern_address(address, match_type)
        postal_pattern = like_pattern_postal(address, match_type)
        clauses_h.append(address_or_postal_clause("h", match_type))
        params_h.extend([address_pattern, postal_pattern])
        family_address_sql = (
            f"(({family_has_address_sql()} AND {family_address_match_sql(match_type)}) OR "
            f"(NOT {family_has_address_sql()} AND {address_or_postal_clause('h', match_type)}))"
        )
        clauses_f.append(family_address_sql)
        params_f.extend([address_pattern, postal_pattern, address_pattern, postal_pattern])
    if phone:
        digits = collapse_spaces(normalize_phone(phone))
        pattern = digits if match_type == "exact" else like_pattern(digits, match_type)
        phone_sql_h = (
            f"({phone_clause('h.' + ident(COLUMNS.phone), match_type)} OR "
            f"{phone_clause('h.' + ident(COLUMNS.mobile), match_type)})"
        )
        clauses_h.append(phone_sql_h)
        params_h.extend([pattern, pattern])
        family_phone_sql = (
            f"(({family_has_phone_sql()} AND {family_phone_match_sql(match_type)}) OR "
            f"(NOT {family_has_phone_sql()} AND NOT {family_has_address_sql()} "
            f"AND {phone_sql_h}))"
        )
        clauses_f.append(family_phone_sql)
        params_f.extend([pattern, pattern, pattern, pattern])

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


def like_pattern_postal(address: str, match_type: str) -> str:
    digits = collapse_spaces(normalize_postal_code(address))
    if match_type == "exact":
        return digits
    return like_pattern(digits, match_type)


def get_member(
    settings: Settings, member_id: str, *, include_contact: bool = False
) -> dict[str, Any] | None:
    kind, number = parse_member_id(member_id)
    labels = load_ledger_labels(settings)
    if kind == HOUSEHOLDER_ID_PREFIX:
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
    h.{ident(COLUMNS.name)} AS person_name,
    h.{ident(COLUMNS.name_kana)} AS person_kana,
    h.{ident(COLUMNS.relationship)} AS relationship,
    h.{ident(COLUMNS.ledger_class)} AS ledger_class{contact_sql}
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
        if include_contact:
            detail.update(_contact_from_row(row, source="household"))
        return detail

    sql = f"""
SELECT
    f.{ident(COLUMNS.family_id)} AS family_id,
    f.{ident(COLUMNS.household_id)} AS household_id,
    f.{ident(COLUMNS.name)} AS person_name,
    f.{ident(COLUMNS.name_kana)} AS person_kana,
    f.{ident(COLUMNS.relationship)} AS relationship,
    f.{ident(COLUMNS.family_class)} AS family_class,
    h.{ident(COLUMNS.ledger_class)} AS ledger_class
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
    if include_contact:
        detail.update(_family_contact(settings, number, int(row["household_id"])))
    return detail


def _family_contact(settings: Settings, family_id: int, household_id: int) -> dict[str, Any]:
    family_row = _family_address(settings, family_id)
    household_row = _household_contact(settings, household_id)
    family_has_address = _has_address(family_row)
    family_has_phone = _has_phone(family_row)
    household = household_row or {}

    if family_has_address:
        address_source = "family"
        address_row = family_row or {}
    else:
        address_source = "household" if household_row else "unknown"
        address_row = household

    if family_has_phone:
        phone_source = "family"
        phone_row = family_row or {}
    elif family_has_address:
        # 個別住所がある家族は別居の可能性があるため、戸主電話を本人連絡先にしない。
        phone_source = "unknown"
        phone_row = {}
    else:
        phone_source = "household" if household_row else "unknown"
        phone_row = household

    if address_source == "family" or phone_source == "family":
        contact_source = "family"
    elif address_source == "household" or phone_source == "household":
        contact_source = "household"
    else:
        contact_source = "unknown"

    return {
        "postal_code": as_text(address_row.get("postal_code")),
        "address": _join_address(
            address_row.get("address1"),
            address_row.get("address2"),
            address_row.get("address3"),
        ),
        "phone": as_text(phone_row.get("phone")),
        "mobile": as_text(phone_row.get("mobile")),
        "contact_source": contact_source,
        "address_source": address_source,
        "phone_source": phone_source,
    }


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
    return fetch_one(settings, sql, (family_id,))


def _household_contact(settings: Settings, household_id: int) -> dict[str, Any] | None:
    sql = f"""
SELECT
    h.{ident(COLUMNS.postal_code)} AS postal_code,
    h.{ident(COLUMNS.address1)} AS address1,
    h.{ident(COLUMNS.address2)} AS address2,
    h.{ident(COLUMNS.address3)} AS address3,
    h.{ident(COLUMNS.phone)} AS phone,
    h.{ident(COLUMNS.mobile)} AS mobile
FROM {ident(HOUSEHOLD_TABLE)} AS h
WHERE h.{ident(COLUMNS.household_id)} = ?
"""
    return fetch_one(settings, sql, (household_id,))


def _has_address(row: dict[str, Any] | None) -> bool:
    if not row:
        return False
    return any(as_text(row.get(key)) for key in ("postal_code", "address1", "address2", "address3"))


def _has_phone(row: dict[str, Any] | None) -> bool:
    if not row:
        return False
    return any(as_text(row.get(key)) for key in ("phone", "mobile"))


def _contact_from_row(row: dict[str, Any], *, source: str) -> dict[str, Any]:
    return {
        "postal_code": as_text(row.get("postal_code")),
        "address": _join_address(row.get("address1"), row.get("address2"), row.get("address3")),
        "phone": as_text(row.get("phone")),
        "mobile": as_text(row.get("mobile")),
        "contact_source": source,
        "address_source": source,
        "phone_source": source,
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
