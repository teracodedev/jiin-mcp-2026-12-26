"""重複候補の検出。同一と決めつけない。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.query import fetch_all, ident
from jiin_mcp.database.schema_mapping import COLUMNS, HOUSEHOLD_TABLE, TRANSACTION_TABLE
from jiin_mcp.database.write_connection import read_settings_for_write
from jiin_mcp.utils.normalization import collapse_spaces, normalize_phone


def household_duplicate_candidates(
    settings: Settings,
    *,
    name: str | None,
    address1: str | None,
    phone: str | None,
) -> list[dict[str, Any]]:
    read_settings = read_settings_for_write(settings)
    candidates: list[dict[str, Any]] = []
    if name:
        rows = fetch_all(
            read_settings,
            f"SELECT {ident(COLUMNS.household_id)} AS household_id, "
            f"{ident(COLUMNS.name)} AS name "
            f"FROM {ident(HOUSEHOLD_TABLE)} WHERE {ident(COLUMNS.name)} = ?",
            (name,),
        )
        for row in rows:
            candidates.append(
                {
                    "reason": "same_name",
                    "household_id": str(int(row["household_id"])),
                    "name": row.get("name"),
                }
            )
    if address1:
        rows = fetch_all(
            read_settings,
            f"SELECT {ident(COLUMNS.household_id)} AS household_id, "
            f"{ident(COLUMNS.name)} AS name, {ident(COLUMNS.address1)} AS address1 "
            f"FROM {ident(HOUSEHOLD_TABLE)} WHERE {ident(COLUMNS.address1)} = ?",
            (address1,),
        )
        for row in rows:
            candidates.append(
                {
                    "reason": "same_address",
                    "household_id": str(int(row["household_id"])),
                    "name": row.get("name"),
                }
            )
    if phone:
        target = normalize_phone(phone)
        rows = fetch_all(
            read_settings,
            f"SELECT {ident(COLUMNS.household_id)} AS household_id, "
            f"{ident(COLUMNS.name)} AS name, {ident(COLUMNS.phone)} AS phone, "
            f"{ident(COLUMNS.mobile)} AS mobile FROM {ident(HOUSEHOLD_TABLE)}",
        )
        for row in rows:
            phones = {
                normalize_phone(str(row.get("phone") or "")),
                normalize_phone(str(row.get("mobile") or "")),
            }
            if target and target in phones:
                candidates.append(
                    {
                        "reason": "same_phone",
                        "household_id": str(int(row["household_id"])),
                        "name": row.get("name"),
                    }
                )
    unique: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for item in candidates:
        key = (str(item["reason"]), str(item["household_id"]))
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def payment_duplicate_candidates(
    settings: Settings,
    *,
    household_id: int,
    category_id: int,
    payment_date: str,
    amount: int,
) -> list[dict[str, Any]]:
    read_settings = read_settings_for_write(settings)
    rows = fetch_all(
        read_settings,
        f"SELECT {ident(COLUMNS.transaction_id)} AS transaction_id, "
        f"{ident(COLUMNS.household_id)} AS household_id, "
        f"{ident(COLUMNS.transaction_category_id)} AS category_id, "
        f"{ident(COLUMNS.transaction_date)} AS payment_date, "
        f"{ident(COLUMNS.income_amount)} AS amount "
        f"FROM {ident(TRANSACTION_TABLE)} "
        f"WHERE {ident(COLUMNS.household_id)} = ? AND {ident(COLUMNS.transaction_category_id)} = ?",
        (household_id, category_id),
    )
    candidates: list[dict[str, Any]] = []
    for row in rows:
        stored_date = str(row.get("payment_date") or "")[:10]
        stored_amount = row.get("amount")
        if stored_date == payment_date and stored_amount is not None:
            try:
                same_amount = int(stored_amount) == int(amount)
            except TypeError, ValueError:
                same_amount = False
            if same_amount:
                candidates.append(
                    {
                        "reason": "same_household_date_amount_category",
                        "transaction_id": str(int(row["transaction_id"])),
                    }
                )
    return candidates


def names_similar(left: str | None, right: str | None) -> bool:
    if not left or not right:
        return False
    return collapse_spaces(left) == collapse_spaces(right)
