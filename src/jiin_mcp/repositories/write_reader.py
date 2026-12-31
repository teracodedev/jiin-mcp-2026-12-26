"""書き込み準備のための読み取り。読み取り専用接続だけを使う。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.query import fetch_all, fetch_one, ident, table_columns
from jiin_mcp.database.schema_mapping import (
    CEMETERY_LOCATION_TABLE,
    CEMETERY_TABLE,
    COLUMNS,
    FAMILY_ADDRESS_TABLE,
    FAMILY_TABLE,
    HOUSEHOLD_TABLE,
    LEDGER_CLASS_TABLE,
    TRANSACTION_CATEGORY_TABLE,
    TRANSACTION_TABLE,
)
from jiin_mcp.database.write_connection import read_settings_for_write
from jiin_mcp.errors import app_error
from jiin_mcp.utils.dates import as_date


def _settings(settings: Settings) -> Settings:
    return read_settings_for_write(settings)


def require_columns(settings: Settings, table: str, columns: tuple[str, ...]) -> set[str]:
    existing = table_columns(_settings(settings), table)
    missing = [column for column in columns if column not in existing]
    if missing:
        raise app_error("SCHEMA_MAPPING_ERROR")
    return existing


def get_household_row(settings: Settings, household_id: int) -> dict[str, Any] | None:
    read_settings = _settings(settings)
    columns = table_columns(read_settings, HOUSEHOLD_TABLE)
    select = [
        COLUMNS.household_id,
        COLUMNS.name,
        COLUMNS.name_kana,
        COLUMNS.postal_code,
        COLUMNS.address1,
        COLUMNS.address2,
        COLUMNS.address3,
        COLUMNS.phone,
        COLUMNS.mobile,
        COLUMNS.ledger_class,
    ]
    extra = [name for name in ("地区ID", "新規登録日", "ｶﾅ行", "住所履歴") if name in columns]
    sql = (
        "SELECT "
        + ", ".join(ident(name) for name in select + extra)
        + f" FROM {ident(HOUSEHOLD_TABLE)} WHERE {ident(COLUMNS.household_id)} = ?"
    )
    return fetch_one(read_settings, sql, (household_id,))


def get_family_row(settings: Settings, family_id: int) -> dict[str, Any] | None:
    read_settings = _settings(settings)
    columns = table_columns(read_settings, FAMILY_TABLE)
    select = [
        COLUMNS.family_id,
        COLUMNS.household_id,
        COLUMNS.name,
        COLUMNS.name_kana,
        COLUMNS.family_class,
        COLUMNS.relationship,
        COLUMNS.dharma_name,
        COLUMNS.dharma_name_kana,
        COLUMNS.death_date,
        COLUMNS.era_id,
        COLUMNS.death_year_era,
        COLUMNS.death_month,
        COLUMNS.death_day,
        COLUMNS.age_at_death,
        COLUMNS.birth_date,
    ]
    present = [name for name in select if name in columns]
    sql = (
        "SELECT "
        + ", ".join(ident(name) for name in present)
        + f" FROM {ident(FAMILY_TABLE)} WHERE {ident(COLUMNS.family_id)} = ?"
    )
    return fetch_one(read_settings, sql, (family_id,))


def get_family_address_row(settings: Settings, family_id: int) -> dict[str, Any] | None:
    read_settings = _settings(settings)
    sql = f"SELECT * FROM {ident(FAMILY_ADDRESS_TABLE)} WHERE {ident(COLUMNS.family_id)} = ?"
    return fetch_one(read_settings, sql, (family_id,))


def get_cemetery_row(settings: Settings, cemetery_id: int) -> dict[str, Any] | None:
    read_settings = _settings(settings)
    sql = f"SELECT * FROM {ident(CEMETERY_TABLE)} WHERE {ident(COLUMNS.cemetery_id)} = ?"
    return fetch_one(read_settings, sql, (cemetery_id,))


def get_transaction_row(settings: Settings, transaction_id: int) -> dict[str, Any] | None:
    read_settings = _settings(settings)
    sql = f"SELECT * FROM {ident(TRANSACTION_TABLE)} WHERE {ident(COLUMNS.transaction_id)} = ?"
    return fetch_one(read_settings, sql, (transaction_id,))


def master_exists(settings: Settings, table: str, column: str, value: int) -> bool:
    read_settings = _settings(settings)
    row = fetch_one(
        read_settings,
        f"SELECT {ident(column)} AS id FROM {ident(table)} WHERE {ident(column)} = ?",
        (value,),
    )
    return row is not None


def ledger_class_exists(settings: Settings, ledger_class: int) -> bool:
    return master_exists(settings, LEDGER_CLASS_TABLE, COLUMNS.ledger_class, ledger_class)


def category_exists(settings: Settings, category_id: int) -> bool:
    return master_exists(
        settings, TRANSACTION_CATEGORY_TABLE, COLUMNS.transaction_category_id, category_id
    )


def cemetery_location_exists(settings: Settings, location_id: int) -> bool:
    return master_exists(
        settings, CEMETERY_LOCATION_TABLE, COLUMNS.cemetery_location_id, location_id
    )


def list_family_in_household(settings: Settings, household_id: int) -> list[dict[str, Any]]:
    read_settings = _settings(settings)
    return fetch_all(
        read_settings,
        f"SELECT {ident(COLUMNS.family_id)} AS family_id, {ident(COLUMNS.name)} AS name, "
        f"{ident(COLUMNS.family_class)} AS family_class, {ident(COLUMNS.death_date)} AS death_date "
        f"FROM {ident(FAMILY_TABLE)} WHERE {ident(COLUMNS.household_id)} = ?",
        (household_id,),
    )


def next_line_number(settings: Settings, table: str, household_id: int | None = None) -> int:
    read_settings = _settings(settings)
    if household_id is None:
        row = fetch_one(
            read_settings,
            f"SELECT MAX({ident(COLUMNS.line_number)}) AS n FROM {ident(table)}",
        )
    else:
        row = fetch_one(
            read_settings,
            f"SELECT MAX({ident(COLUMNS.line_number)}) AS n FROM {ident(table)} "
            f"WHERE {ident(COLUMNS.household_id)} = ?",
            (household_id,),
        )
    current = 0 if row is None or row.get("n") is None else int(row["n"])
    return current + 1


def household_snapshot(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "household_id": row.get(COLUMNS.household_id) or row.get("household_id"),
        "name": row.get(COLUMNS.name) or row.get("name"),
        "name_kana": row.get(COLUMNS.name_kana),
        "postal_code": row.get(COLUMNS.postal_code),
        "address1": row.get(COLUMNS.address1),
        "address2": row.get(COLUMNS.address2),
        "address3": row.get(COLUMNS.address3),
        "phone": row.get(COLUMNS.phone),
        "mobile": row.get(COLUMNS.mobile),
        "ledger_class": row.get(COLUMNS.ledger_class),
    }


def family_snapshot(row: dict[str, Any], address: dict[str, Any] | None) -> dict[str, Any]:
    death = as_date(row.get(COLUMNS.death_date))
    birth = as_date(row.get(COLUMNS.birth_date))
    snapshot = {
        "family_id": row.get(COLUMNS.family_id),
        "household_id": row.get(COLUMNS.household_id),
        "name": row.get(COLUMNS.name),
        "name_kana": row.get(COLUMNS.name_kana),
        "family_class": row.get(COLUMNS.family_class),
        "relationship": row.get(COLUMNS.relationship),
        "dharma_name": row.get(COLUMNS.dharma_name),
        "dharma_name_kana": row.get(COLUMNS.dharma_name_kana),
        "death_date": death.isoformat() if death else None,
        "era_id": row.get(COLUMNS.era_id),
        "death_year_era": row.get(COLUMNS.death_year_era),
        "death_month": row.get(COLUMNS.death_month),
        "death_day": row.get(COLUMNS.death_day),
        "age_at_death": row.get(COLUMNS.age_at_death),
        "birth_date": birth.isoformat() if birth else None,
        "address": None,
    }
    if address:
        snapshot["address"] = {
            "postal_code": address.get(COLUMNS.postal_code),
            "address1": address.get(COLUMNS.address1),
            "address2": address.get(COLUMNS.address2),
            "address3": address.get(COLUMNS.address3),
            "phone": address.get(COLUMNS.phone),
            "mobile": address.get(COLUMNS.mobile),
        }
    return snapshot
