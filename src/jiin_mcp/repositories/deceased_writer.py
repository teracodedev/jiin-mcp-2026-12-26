"""過去帳の限定書き込み。既存の年忌予約は更新しない。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.database.metadata import quote_ident
from jiin_mcp.database.schema_mapping import COLUMNS, FAMILY_CLASS_DECEASED, FAMILY_TABLE
from jiin_mcp.database.transaction import execute_dml, fetch_write_rows, last_autonumber
from jiin_mcp.errors import app_error
from jiin_mcp.write.fields import DECEASED_UPDATE_FIELDS


def _ident(name: str) -> str:
    return quote_ident(name)


def register_existing_member(connection: Any, family_id: int, values: dict[str, Any]) -> int:
    current = fetch_write_rows(
        connection,
        f"SELECT * FROM {_ident(FAMILY_TABLE)} WHERE {_ident(COLUMNS.family_id)} = ?",
        (family_id,),
    )
    if not current:
        raise app_error("INVALID_TARGET")
    if int(current[0].get(COLUMNS.family_class) or 0) == FAMILY_CLASS_DECEASED:
        raise app_error("INVALID_TARGET", "既に過去帳へ登録されています。")
    assignments = [f"{_ident(COLUMNS.family_class)} = ?"]
    params: list[Any] = [FAMILY_CLASS_DECEASED]
    mapping = {
        "dharma_name": COLUMNS.dharma_name,
        "dharma_name_kana": COLUMNS.dharma_name_kana,
        "death_date": COLUMNS.death_date,
        "age_at_death": COLUMNS.age_at_death,
        "era_id": COLUMNS.era_id,
        "death_year_era": COLUMNS.death_year_era,
        "death_month": COLUMNS.death_month,
        "death_day": COLUMNS.death_day,
        "relationship": COLUMNS.relationship,
        "secular_name": COLUMNS.name,
        "secular_name_kana": COLUMNS.name_kana,
    }
    for key, column in mapping.items():
        if key in values and values[key] is not None:
            assignments.append(f"{_ident(column)} = ?")
            params.append(values[key])
    params.extend([family_id, current[0].get(COLUMNS.family_class)])
    sql = (
        f"UPDATE {_ident(FAMILY_TABLE)} SET "
        + ", ".join(assignments)
        + f" WHERE {_ident(COLUMNS.family_id)} = ? AND {_ident(COLUMNS.family_class)} = ?"
    )
    affected = execute_dml(connection, sql, params)
    if affected != 1:
        raise app_error("WRITE_CONFLICT")
    return affected


def insert_deceased(connection: Any, values: dict[str, Any]) -> int:
    columns = [
        COLUMNS.household_id,
        COLUMNS.name,
        COLUMNS.family_class,
        COLUMNS.death_date,
    ]
    params: list[Any] = [
        values["household_id"],
        values["secular_name"],
        FAMILY_CLASS_DECEASED,
        values.get("death_date"),
    ]
    optional = {
        "secular_name_kana": COLUMNS.name_kana,
        "dharma_name": COLUMNS.dharma_name,
        "dharma_name_kana": COLUMNS.dharma_name_kana,
        "age_at_death": COLUMNS.age_at_death,
        "birth_date": COLUMNS.birth_date,
        "relationship": COLUMNS.relationship,
        "era_id": COLUMNS.era_id,
        "death_year_era": COLUMNS.death_year_era,
        "death_month": COLUMNS.death_month,
        "death_day": COLUMNS.death_day,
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
    return last_autonumber(connection)


def update_deceased(
    connection: Any,
    family_id: int,
    changes: dict[str, Any],
    snapshot: dict[str, Any],
) -> int:
    current = fetch_write_rows(
        connection,
        f"SELECT * FROM {_ident(FAMILY_TABLE)} WHERE {_ident(COLUMNS.family_id)} = ?",
        (family_id,),
    )
    if not current or int(current[0].get(COLUMNS.family_class) or 0) != FAMILY_CLASS_DECEASED:
        raise app_error("INVALID_TARGET")
    assignments: list[str] = []
    params: list[Any] = []
    extra_map = {
        "era_id": COLUMNS.era_id,
        "death_year_era": COLUMNS.death_year_era,
        "death_month": COLUMNS.death_month,
        "death_day": COLUMNS.death_day,
    }
    for field, value in changes.items():
        if field in DECEASED_UPDATE_FIELDS:
            column = DECEASED_UPDATE_FIELDS[field][0]
        elif field in extra_map:
            column = extra_map[field]
        else:
            continue
        assignments.append(f"{_ident(column)} = ?")
        params.append(None if value == "" else value)
    if not assignments:
        raise app_error("INVALID_INPUT", "更新項目が指定されていません。")
    conditions = [
        f"{_ident(COLUMNS.family_id)} = ?",
        f"{_ident(COLUMNS.family_class)} = ?",
    ]
    where_params: list[Any] = [family_id, FAMILY_CLASS_DECEASED]
    if snapshot.get("death_date"):
        conditions.append(f"{_ident(COLUMNS.death_date)} = ?")
        where_params.append(snapshot.get("death_date"))
    sql = (
        f"UPDATE {_ident(FAMILY_TABLE)} SET "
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
