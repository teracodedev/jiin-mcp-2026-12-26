"""入金の限定登録。訂正の物理更新と削除は行わない。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.database.metadata import quote_ident
from jiin_mcp.database.schema_mapping import COLUMNS, TRANSACTION_TABLE
from jiin_mcp.database.transaction import execute_dml, last_autonumber
from jiin_mcp.errors import app_error


def _ident(name: str) -> str:
    return quote_ident(name)


def insert_payment(connection: Any, values: dict[str, Any]) -> int:
    columns = [
        COLUMNS.household_id,
        COLUMNS.transaction_category_id,
        COLUMNS.transaction_date,
        COLUMNS.income_amount,
        COLUMNS.transaction_total,
    ]
    amount = values["amount"]
    params: list[Any] = [
        values["household_id"],
        values["category_id"],
        values["payment_date"],
        amount,
        amount,
    ]
    if values.get("line_number") is not None:
        columns.append(COLUMNS.line_number)
        params.append(values["line_number"])
    sql = (
        f"INSERT INTO {_ident(TRANSACTION_TABLE)} ("
        + ", ".join(_ident(column) for column in columns)
        + ") VALUES ("
        + ", ".join("?" for _ in columns)
        + ")"
    )
    affected = execute_dml(connection, sql, params)
    if affected != 1:
        raise app_error("TRANSACTION_FAILED")
    return last_autonumber(connection)


def reject_correction() -> None:
    raise app_error("PREVIEW_ONLY", "入金訂正は既存ソフトの仕様確認までプレビューのみです。")
