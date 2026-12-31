"""墓地情報の限定書き込み。使用者承継や返還は扱わない。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.database.metadata import quote_ident
from jiin_mcp.database.schema_mapping import CEMETERY_TABLE, COLUMNS
from jiin_mcp.database.transaction import execute_dml, fetch_write_rows, last_autonumber
from jiin_mcp.errors import app_error
from jiin_mcp.write.fields import CEMETERY_UPDATE_FIELDS


def _ident(name: str) -> str:
    return quote_ident(name)


def insert_plot(connection: Any, values: dict[str, Any]) -> int:
    columns = [COLUMNS.household_id, COLUMNS.cemetery_location_id]
    params: list[Any] = [values["household_id"], values["location_id"]]
    optional = {
        "location_aux": COLUMNS.cemetery_location_aux,
        "plot_name": COLUMNS.cemetery_plot_name,
        "fee": COLUMNS.cemetery_fee,
        "height": COLUMNS.cemetery_height,
        "width": COLUMNS.cemetery_width,
        "area": COLUMNS.cemetery_area,
        "line_number": COLUMNS.cemetery_row,
    }
    for key, column in optional.items():
        if key in values and values[key] is not None:
            columns.append(column)
            params.append(values[key])
    sql = (
        f"INSERT INTO {_ident(CEMETERY_TABLE)} ("
        + ", ".join(_ident(column) for column in columns)
        + ") VALUES ("
        + ", ".join("?" for _ in columns)
        + ")"
    )
    affected = execute_dml(connection, sql, params)
    if affected != 1:
        raise app_error("TRANSACTION_FAILED")
    return last_autonumber(connection)


def update_plot(
    connection: Any,
    cemetery_id: int,
    changes: dict[str, Any],
    snapshot: dict[str, Any],
) -> int:
    if not changes:
        raise app_error("INVALID_INPUT", "更新項目が指定されていません。")
    assignments: list[str] = []
    params: list[Any] = []
    conditions = [f"{_ident(COLUMNS.cemetery_id)} = ?"]
    where_params: list[Any] = [cemetery_id]
    for field, value in changes.items():
        if field not in CEMETERY_UPDATE_FIELDS:
            raise app_error("INVALID_INPUT", "更新できない項目です。")
        column = CEMETERY_UPDATE_FIELDS[field][0]
        assignments.append(f"{_ident(column)} = ?")
        params.append(None if value == "" else value)
        before = snapshot.get(field)
        if before is None or before == "":
            conditions.append(f"({_ident(column)} IS NULL OR {_ident(column)} = ?)")
            where_params.append(before if before is not None else "")
        else:
            conditions.append(f"{_ident(column)} = ?")
            where_params.append(before)
    sql = (
        f"UPDATE {_ident(CEMETERY_TABLE)} SET "
        + ", ".join(assignments)
        + " WHERE "
        + " AND ".join(conditions)
    )
    affected = execute_dml(connection, sql, [*params, *where_params])
    if affected == 0:
        raise app_error("WRITE_CONFLICT")
    if affected != 1:
        raise app_error("TRANSACTION_FAILED")
    return affected


def read_plot(connection: Any, cemetery_id: int) -> dict[str, Any] | None:
    rows = fetch_write_rows(
        connection,
        f"SELECT * FROM {_ident(CEMETERY_TABLE)} WHERE {_ident(COLUMNS.cemetery_id)} = ?",
        (cemetery_id,),
    )
    return rows[0] if rows else None
