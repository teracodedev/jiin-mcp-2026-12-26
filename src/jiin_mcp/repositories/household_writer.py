"""戸主テーブルへの限定書き込み。許可カラム以外は更新しない。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.database.metadata import quote_ident
from jiin_mcp.database.schema_mapping import COLUMNS, HOUSEHOLD_TABLE
from jiin_mcp.database.transaction import execute_dml, fetch_write_rows, last_autonumber
from jiin_mcp.errors import app_error
from jiin_mcp.write.fields import HOUSEHOLD_UPDATE_FIELDS


def _ident(name: str) -> str:
    return quote_ident(name)


def insert_household(connection: Any, values: dict[str, Any]) -> int:
    columns = [COLUMNS.name]
    params: list[Any] = [values["name"]]
    optional = {
        "name_kana": COLUMNS.name_kana,
        "postal_code": COLUMNS.postal_code,
        "address1": COLUMNS.address1,
        "address2": COLUMNS.address2,
        "address3": COLUMNS.address3,
        "phone": COLUMNS.phone,
        "mobile": COLUMNS.mobile,
        "ledger_class": COLUMNS.ledger_class,
        "district_id": COLUMNS.district_id,
        "registered_on": COLUMNS.registered_on,
    }
    for key, column in optional.items():
        if key in values and values[key] is not None:
            columns.append(column)
            params.append(values[key])
    placeholders = ", ".join("?" for _ in columns)
    sql = (
        f"INSERT INTO {_ident(HOUSEHOLD_TABLE)} ("
        + ", ".join(_ident(column) for column in columns)
        + f") VALUES ({placeholders})"
    )
    affected = execute_dml(connection, sql, params)
    if affected != 1:
        raise app_error("TRANSACTION_FAILED")
    return last_autonumber(connection)


def update_household(
    connection: Any,
    household_id: int,
    changes: dict[str, Any],
    snapshot: dict[str, Any],
) -> int:
    if not changes:
        raise app_error("INVALID_INPUT", "更新項目が指定されていません。")
    assignments: list[str] = []
    params: list[Any] = []
    conditions = [f"{_ident(COLUMNS.household_id)} = ?"]
    where_params: list[Any] = [household_id]
    for field, value in changes.items():
        if field not in HOUSEHOLD_UPDATE_FIELDS:
            raise app_error("INVALID_INPUT", "更新できない項目です。")
        column = HOUSEHOLD_UPDATE_FIELDS[field][0]
        assignments.append(f"{_ident(column)} = ?")
        params.append(None if value == "" else value)
        before = snapshot.get(field)
        if before is None or before == "":
            conditions.append(f"{_ident(column)} IS NULL")
        else:
            conditions.append(f"{_ident(column)} = ?")
            where_params.append(before)
    sql = (
        f"UPDATE {_ident(HOUSEHOLD_TABLE)} SET "
        + ", ".join(assignments)
        + " WHERE "
        + " AND ".join(conditions)
    )
    affected = execute_dml(connection, sql, [*params, *where_params])
    if affected == 0:
        raise app_error("WRITE_CONFLICT")
    if affected != 1:
        raise app_error("TRANSACTION_FAILED", "想定外の件数が更新されました。")
    return affected


def read_household(connection: Any, household_id: int) -> dict[str, Any] | None:
    rows = fetch_write_rows(
        connection,
        f"SELECT * FROM {_ident(HOUSEHOLD_TABLE)} WHERE {_ident(COLUMNS.household_id)} = ?",
        (household_id,),
    )
    return rows[0] if rows else None
