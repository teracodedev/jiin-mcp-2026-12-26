"""家族と家族住所の限定書き込み。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.database.metadata import quote_ident
from jiin_mcp.database.schema_mapping import (
    COLUMNS,
    FAMILY_ADDRESS_TABLE,
    FAMILY_CLASS_LIVING,
    FAMILY_TABLE,
)
from jiin_mcp.database.transaction import execute_dml, fetch_write_rows, last_autonumber
from jiin_mcp.errors import app_error
from jiin_mcp.write.fields import FAMILY_ADDRESS_FIELDS, FAMILY_UPDATE_FIELDS


def _ident(name: str) -> str:
    return quote_ident(name)


def insert_family_member(connection: Any, values: dict[str, Any]) -> int:
    columns = [COLUMNS.household_id, COLUMNS.name, COLUMNS.family_class]
    params: list[Any] = [values["household_id"], values["name"], FAMILY_CLASS_LIVING]
    optional = {
        "name_kana": COLUMNS.name_kana,
        "relationship": COLUMNS.relationship,
        "birth_date": COLUMNS.birth_date,
        "line_number": COLUMNS.line_number,
    }
    for key, column in optional.items():
        if key in values and values[key] is not None:
            columns.append(column)
            params.append(values[key])
    sql = (
        f"INSERT INTO {_ident(FAMILY_TABLE)} ("
        + ", ".join(_ident(column) for column in columns)
        + ") VALUES ("
        + ", ".join("?" for _ in columns)
        + ")"
    )
    affected = execute_dml(connection, sql, params)
    if affected != 1:
        raise app_error("TRANSACTION_FAILED")
    family_id = last_autonumber(connection)
    address_values = values.get("address") or {}
    if any(address_values.get(key) not in (None, "") for key in FAMILY_ADDRESS_FIELDS):
        insert_family_address(connection, family_id, address_values)
    return family_id


def insert_family_address(connection: Any, family_id: int, values: dict[str, Any]) -> None:
    columns = [COLUMNS.family_id]
    params: list[Any] = [family_id]
    for field, (column, _label, _size) in FAMILY_ADDRESS_FIELDS.items():
        if field in values:
            columns.append(column)
            params.append(None if values[field] == "" else values[field])
    sql = (
        f"INSERT INTO {_ident(FAMILY_ADDRESS_TABLE)} ("
        + ", ".join(_ident(column) for column in columns)
        + ") VALUES ("
        + ", ".join("?" for _ in columns)
        + ")"
    )
    affected = execute_dml(connection, sql, params)
    if affected != 1:
        raise app_error("TRANSACTION_FAILED")


def update_family_member(
    connection: Any,
    family_id: int,
    changes: dict[str, Any],
    snapshot: dict[str, Any],
) -> int:
    family_changes = {key: value for key, value in changes.items() if key in FAMILY_UPDATE_FIELDS}
    address_changes = {key: value for key, value in changes.items() if key in FAMILY_ADDRESS_FIELDS}
    affected = 0
    if family_changes:
        assignments: list[str] = []
        params: list[Any] = []
        conditions = [f"{_ident(COLUMNS.family_id)} = ?"]
        where_params: list[Any] = [family_id]
        for field, value in family_changes.items():
            column = FAMILY_UPDATE_FIELDS[field][0]
            assignments.append(f"{_ident(column)} = ?")
            params.append(None if value == "" else value)
            before = snapshot.get(field)
            if before is None or before == "":
                conditions.append(f"{_ident(column)} IS NULL")
            else:
                conditions.append(f"{_ident(column)} = ?")
                where_params.append(before)
        sql = (
            f"UPDATE {_ident(FAMILY_TABLE)} SET "
            + ", ".join(assignments)
            + " WHERE "
            + " AND ".join(conditions)
        )
        updated = execute_dml(connection, sql, [*params, *where_params])
        if updated == 0:
            raise app_error("WRITE_CONFLICT")
        if updated != 1:
            raise app_error("TRANSACTION_FAILED")
        affected += updated
    if address_changes:
        existing = fetch_write_rows(
            connection,
            f"SELECT * FROM {_ident(FAMILY_ADDRESS_TABLE)} WHERE {_ident(COLUMNS.family_id)} = ?",
            (family_id,),
        )
        if existing:
            assignments = []
            params = []
            before_address = snapshot.get("address") or {}
            conditions = [f"{_ident(COLUMNS.family_id)} = ?"]
            where_params = [family_id]
            for field, value in address_changes.items():
                column = FAMILY_ADDRESS_FIELDS[field][0]
                assignments.append(f"{_ident(column)} = ?")
                params.append(None if value == "" else value)
                before = before_address.get(field)
                if before is None or before == "":
                    conditions.append(f"{_ident(column)} IS NULL")
                else:
                    conditions.append(f"{_ident(column)} = ?")
                    where_params.append(before)
            sql = (
                f"UPDATE {_ident(FAMILY_ADDRESS_TABLE)} SET "
                + ", ".join(assignments)
                + " WHERE "
                + " AND ".join(conditions)
            )
            updated = execute_dml(connection, sql, [*params, *where_params])
            if updated == 0:
                raise app_error("WRITE_CONFLICT")
            if updated != 1:
                raise app_error("TRANSACTION_FAILED")
            affected += updated
        else:
            insert_family_address(connection, family_id, address_changes)
            affected += 1
    if affected == 0:
        raise app_error("INVALID_INPUT", "更新項目が指定されていません。")
    return affected


def read_family(connection: Any, family_id: int) -> dict[str, Any] | None:
    rows = fetch_write_rows(
        connection,
        f"SELECT * FROM {_ident(FAMILY_TABLE)} WHERE {_ident(COLUMNS.family_id)} = ?",
        (family_id,),
    )
    return rows[0] if rows else None
