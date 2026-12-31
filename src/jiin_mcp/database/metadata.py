"""Accessデータベースのメタデータ取得。実レコードは読まない。"""

from __future__ import annotations

import logging
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.connection import readonly_connection, require_database_settings
from jiin_mcp.database.dao import (
    autonumber_columns_dao,
    dao_available,
    describe_columns_dao,
    get_primary_keys_dao,
    list_relationships_dao,
)
from jiin_mcp.database.exceptions import DatabaseError, database_error
from jiin_mcp.database.validation import validate_mdb_path

logger = logging.getLogger("jiin_mcp.database")

DEFAULT_LIMIT = 50
MAX_LIMIT = 200
MAX_NAME_FILTER = 100
MAX_TABLE_NAME = 64
SYSTEM_TABLE_TYPES = frozenset({"SYSTEM TABLE", "SYSTEM VIEW", "ACCESS TABLE"})
TEMP_TABLE_TYPES = frozenset({"GLOBAL TEMPORARY", "LOCAL TEMPORARY"})
LINK_TABLE_TYPES = frozenset({"LINK", "PASS-THROUGH"})
LOCAL_TABLE_TYPES = frozenset({"TABLE"})
VIEW_TABLE_TYPES = frozenset({"VIEW"})
SQL_TABLE_STAT = 0


def quote_ident(name: str) -> str:
    return "[" + name.replace("]", "]]") + "]"


def normalize_limit(limit: int | None) -> int:
    if limit is None:
        return DEFAULT_LIMIT
    if limit < 1:
        raise database_error("INTERNAL_ERROR", "limit は1以上で指定してください。")
    return min(limit, MAX_LIMIT)


def normalize_offset(offset: int | None) -> int:
    if offset is None:
        return 0
    if offset < 0:
        raise database_error("INTERNAL_ERROR", "offset は0以上で指定してください。")
    return offset


def _is_system_table(name: str, table_type: str) -> bool:
    lowered = name.lower()
    if lowered.startswith("msys") or lowered.startswith("~"):
        return True
    return table_type.upper() in SYSTEM_TABLE_TYPES or table_type.upper() in TEMP_TABLE_TYPES


def _safe_remarks(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text[:200]


def _fetch_table_rows(cursor: Any) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for row in cursor.tables():
        name = str(row.table_name)
        table_type = str(row.table_type or "")
        if _is_system_table(name, table_type):
            continue
        rows.append(
            {
                "name": name,
                "table_type": table_type,
                "remarks": _safe_remarks(getattr(row, "remarks", None)),
            }
        )
    rows.sort(key=lambda item: item["name"])
    return rows


def _table_kind(table_type: str) -> dict[str, Any]:
    upper = table_type.upper()
    if upper in LINK_TABLE_TYPES:
        return {"kind": "link", "is_link": True, "is_local": False}
    if upper in LOCAL_TABLE_TYPES:
        return {"kind": "table", "is_link": False, "is_local": True}
    if upper in VIEW_TABLE_TYPES:
        return {"kind": "view", "is_link": False, "is_local": False}
    return {"kind": "other", "is_link": None, "is_local": None}


def _find_table(tables: list[dict[str, Any]], table_name: str) -> dict[str, Any]:
    for table in tables:
        if table["name"] == table_name:
            return table
    raise database_error("TABLE_NOT_FOUND")


def validate_table_name(table_name: str) -> str:
    if not isinstance(table_name, str):
        raise database_error("INVALID_TABLE_NAME")
    name = table_name.strip()
    if not name or len(name) > MAX_TABLE_NAME:
        raise database_error("INVALID_TABLE_NAME")
    if name.lower().startswith("msys") or name.startswith("~"):
        raise database_error("INVALID_TABLE_NAME", "システムテーブルにはアクセスしません。")
    forbidden = (";", "--", "/*", "*/", "\x00", "'", '"')
    if any(token in name for token in forbidden):
        raise database_error("INVALID_TABLE_NAME")
    return name


def _index_map(cursor: Any, table_name: str) -> dict[str, Any]:
    try:
        rows = list(cursor.statistics(table=table_name, unique=False))
    except Exception as exc:
        logger.info("インデックス情報を取得できません error=%s", type(exc).__name__)
        return {"supported": False, "indexes": []}

    grouped: dict[str, dict[str, Any]] = {}
    for row in rows:
        index_name = getattr(row, "index_name", None)
        column_name = getattr(row, "column_name", None)
        index_type = getattr(row, "type", None)
        if not index_name or not column_name or index_type == SQL_TABLE_STAT:
            continue
        entry = grouped.setdefault(
            str(index_name),
            {
                "name": str(index_name),
                "unique": not bool(getattr(row, "non_unique", 1)),
                "primary_key": str(index_name).lower() == "primarykey",
                "columns": [],
            },
        )
        entry["columns"].append(
            {
                "name": str(column_name),
                "ordinal": getattr(row, "ordinal_position", None),
                "order": getattr(row, "asc_or_desc", None),
            }
        )
    indexes = sorted(grouped.values(), key=lambda item: item["name"])
    for index in indexes:
        index["columns"].sort(key=lambda item: item["ordinal"] or 0)
    return {"supported": True, "indexes": indexes}


def get_overview(settings: Settings) -> dict[str, Any]:
    require_database_settings(settings)
    db_path = validate_mdb_path(settings.db_path)
    file_size = db_path.stat().st_size

    with readonly_connection(settings) as connection:
        cursor = connection.cursor()
        try:
            tables = _fetch_table_rows(cursor)
        finally:
            cursor.close()

    user_tables = [t for t in tables if t["table_type"].upper() in LOCAL_TABLE_TYPES]
    views = [t for t in tables if t["table_type"].upper() in VIEW_TABLE_TYPES]
    links = [t for t in tables if t["table_type"].upper() in LINK_TABLE_TYPES]

    relationship_count: int | None
    relationships_supported: bool
    try:
        relationship_count = len(list_relationships_dao(db_path))
        relationships_supported = True
    except DatabaseError as exc:
        if exc.error_code == "UNSUPPORTED_FEATURE":
            relationship_count = None
            relationships_supported = False
        else:
            raise

    return {
        "database_type": "Microsoft Access",
        "file_format": "mdb",
        "file_size_bytes": file_size,
        "user_table_count": len(user_tables),
        "view_count": len(views),
        "link_table_count": len(links),
        "relationship_count": relationship_count,
        "read_only": True,
        "metadata_support": {
            "tables": True,
            "columns": True,
            "indexes": True,
            "primary_keys": dao_available(),
            "relationships": relationships_supported,
            "primary_keys_via_odbc": False,
            "relationships_via_odbc": False,
        },
    }


def list_tables(
    settings: Settings,
    name_filter: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
) -> dict[str, Any]:
    limit_n = normalize_limit(limit)
    offset_n = normalize_offset(offset)
    needle = (name_filter or "").strip()
    if len(needle) > MAX_NAME_FILTER:
        raise database_error("INVALID_TABLE_NAME", "name_filter が長すぎます。")

    with readonly_connection(settings) as connection:
        cursor = connection.cursor()
        try:
            tables = _fetch_table_rows(cursor)
        finally:
            cursor.close()

    visible = [
        table
        for table in tables
        if table["table_type"].upper() in LOCAL_TABLE_TYPES | LINK_TABLE_TYPES
    ]
    if needle:
        visible = [table for table in visible if needle.casefold() in table["name"].casefold()]

    page = visible[offset_n : offset_n + limit_n]
    items = []
    for table in page:
        kind = _table_kind(table["table_type"])
        items.append(
            {
                "name": table["name"],
                "table_type": table["table_type"],
                "is_local": kind["is_local"],
                "is_link": kind["is_link"],
                "description": table["remarks"],
            }
        )
    truncated = offset_n + len(items) < len(visible)
    result: dict[str, Any] = {
        "tables": items,
        "total": len(visible),
        "returned": len(items),
        "limit": limit_n,
        "offset": offset_n,
        "truncated": truncated,
    }
    if truncated:
        result["next_offset"] = offset_n + len(items)
        result["continue_hint"] = "続きは offset に next_offset を指定して再取得してください。"
    return result


def _require_local_table(settings: Settings, table_name: str) -> tuple[str, Any]:
    name = validate_table_name(table_name)
    with readonly_connection(settings) as connection:
        cursor = connection.cursor()
        try:
            tables = _fetch_table_rows(cursor)
        finally:
            cursor.close()
    table = _find_table(tables, name)
    kind = _table_kind(table["table_type"])
    if kind["is_link"]:
        raise database_error(
            "UNSUPPORTED_FEATURE",
            "リンクテーブルのメタデータは安全のため取得しません。",
        )
    if not kind["is_local"]:
        raise database_error(
            "UNSUPPORTED_FEATURE",
            "ローカルの通常テーブル以外は対象外です。",
        )
    return name, table


_NUMERIC_TYPES = {
    "BYTE",
    "SHORT",
    "LONG",
    "INTEGER",
    "COUNTER",
    "SINGLE",
    "DOUBLE",
    "CURRENCY",
    "DECIMAL",
    "NUMERIC",
    "REAL",
}


def _json_safe_int(value: object) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except TypeError, ValueError:
        return None


def _odbc_type_name(type_code: object) -> str | None:
    name = getattr(type_code, "__name__", None)
    mapping = {
        "int": "INTEGER",
        "str": "VARCHAR",
        "bool": "BIT",
        "float": "DOUBLE",
        "datetime": "DATETIME",
        "date": "DATETIME",
        "Decimal": "CURRENCY",
        "bytearray": "BINARY",
        "bytes": "BINARY",
    }
    if isinstance(name, str) and name in mapping:
        return mapping[name]
    return None


def _columns_from_select(settings: Settings, table_name: str) -> list[dict[str, Any]]:
    """SQLColumns を使わず、空結果の列定義だけを取得する。"""
    with readonly_connection(settings) as connection:
        cursor = connection.cursor()
        try:
            cursor.execute(f"SELECT * FROM {quote_ident(table_name)} WHERE 1 = 0")
            description = list(cursor.description or [])
        except Exception as exc:
            from jiin_mcp.database.connection import classify_odbc_error

            logger.warning("カラム定義の取得に失敗しました error=%s", type(exc).__name__)
            raise classify_odbc_error(exc) from None
        finally:
            cursor.close()
    columns: list[dict[str, Any]] = []
    for ordinal, item in enumerate(description, start=1):
        type_name = _odbc_type_name(item[1] if len(item) > 1 else None)
        size = _json_safe_int(item[3] if len(item) > 3 else None)
        precision = _json_safe_int(item[4] if len(item) > 4 else None)
        decimal_digits = _json_safe_int(item[5] if len(item) > 5 else None)
        nullable = None
        if len(item) > 6 and item[6] is not None:
            nullable = bool(item[6])
        columns.append(
            {
                "name": str(item[0]),
                "type": type_name,
                "ordinal": ordinal,
                "size": size,
                "decimal_digits": decimal_digits,
                "nullable": nullable,
                "auto_number": None,
                "precision": precision if type_name in _NUMERIC_TYPES else None,
            }
        )
    return columns


def _load_column_defs(settings: Settings, table_name: str) -> list[dict[str, Any]]:
    db_path = validate_mdb_path(settings.db_path)
    dao_columns = describe_columns_dao(db_path, table_name)
    if dao_columns:
        return dao_columns
    try:
        return _columns_from_select(settings, table_name)
    except DatabaseError:
        raise
    except Exception as exc:
        logger.warning("テーブル構造の取得に失敗しました error=%s", type(exc).__name__)
        raise database_error("INTERNAL_ERROR", "テーブル構造を取得できませんでした。") from None


def describe_table(settings: Settings, table_name: str) -> dict[str, Any]:
    name, _table = _require_local_table(settings, table_name)
    db_path = validate_mdb_path(settings.db_path)

    column_defs = _load_column_defs(settings, name)
    with readonly_connection(settings) as connection:
        cursor = connection.cursor()
        try:
            indexes = _index_map(cursor, name)
        finally:
            cursor.close()

    pk_columns: set[str] = set()
    pk_supported = True
    try:
        pk_info = get_primary_keys(settings, name)
        pk_columns = {col["name"] for col in pk_info["columns"]}
        pk_supported = bool(pk_info["supported"])
    except DatabaseError as exc:
        if exc.error_code == "UNSUPPORTED_FEATURE":
            pk_supported = False
        else:
            raise

    indexed_columns: set[str] = set()
    if indexes["supported"]:
        for index in indexes["indexes"]:
            for column in index["columns"]:
                indexed_columns.add(column["name"])

    autonumbers = autonumber_columns_dao(db_path, name)
    columns = []
    for item in sorted(column_defs, key=lambda row: row.get("ordinal") or 0):
        type_name = str(item["type"]) if item.get("type") is not None else None
        col_name = str(item["name"])
        is_auto = item.get("auto_number")
        if type_name and type_name.upper() in {"COUNTER", "AUTOINCREMENT"}:
            is_auto = True
        elif autonumbers is not None:
            is_auto = col_name in autonumbers
        size = _json_safe_int(item.get("size"))
        precision = item.get("precision")
        if precision is None and type_name and type_name.upper() in _NUMERIC_TYPES:
            precision = size
        columns.append(
            {
                "name": col_name,
                "type": type_name,
                "ordinal": _json_safe_int(item.get("ordinal")),
                "size": size,
                "precision": _json_safe_int(precision),
                "decimal_digits": _json_safe_int(item.get("decimal_digits")),
                "nullable": item.get("nullable"),
                "primary_key": col_name in pk_columns if pk_supported else None,
                "auto_number": is_auto,
                "indexed": col_name in indexed_columns if indexes["supported"] else None,
            }
        )

    return {
        "table_name": name,
        "column_count": len(columns),
        "columns": columns,
        "primary_key_supported": pk_supported,
        "indexes_supported": indexes["supported"],
    }


def get_primary_keys(settings: Settings, table_name: str) -> dict[str, Any]:
    name, _table = _require_local_table(settings, table_name)
    db_path = validate_mdb_path(settings.db_path)
    info = get_primary_keys_dao(db_path, name)
    return {
        "table_name": name,
        "supported": info["supported"],
        "exists": info["exists"],
        "primary_key_name": info["primary_key_name"],
        "columns": info["columns"],
    }


def get_indexes(settings: Settings, table_name: str) -> dict[str, Any]:
    name, _table = _require_local_table(settings, table_name)
    with readonly_connection(settings) as connection:
        cursor = connection.cursor()
        try:
            indexes = _index_map(cursor, name)
            try:
                pk = get_primary_keys_dao(validate_mdb_path(settings.db_path), name)
                pk_index_name = pk["primary_key_name"]
            except DatabaseError:
                pk_index_name = None
        finally:
            cursor.close()

    if not indexes["supported"]:
        return {
            "table_name": name,
            "supported": False,
            "indexes": None,
            "reason": "このドライバーではインデックス情報を取得できません。",
        }

    result_indexes = []
    for index in indexes["indexes"]:
        is_primary = index["primary_key"] or (
            pk_index_name is not None and index["name"] == pk_index_name
        )
        result_indexes.append(
            {
                "name": index["name"],
                "unique": index["unique"],
                "primary_key": is_primary,
                "columns": index["columns"],
            }
        )
    return {
        "table_name": name,
        "supported": True,
        "indexes": result_indexes,
    }


def get_relationships(
    settings: Settings,
    table_name: str | None = None,
    limit: int | None = None,
    offset: int | None = None,
) -> dict[str, Any]:
    limit_n = normalize_limit(limit)
    offset_n = normalize_offset(offset)
    require_database_settings(settings)
    db_path = validate_mdb_path(settings.db_path)

    # ODBCでは取得できないことを先に確認し、推測でリレーションを作らない。
    with readonly_connection(settings) as connection:
        cursor = connection.cursor()
        odbc_supported = True
        try:
            try:
                # システムテーブルには触れず、関数の対応有無だけを確認する。
                cursor.foreignKeys()
            except Exception as exc:
                state = ""
                args = getattr(exc, "args", ())
                if args and isinstance(args[0], str):
                    state = args[0][:5]
                logger.info(
                    "ODBCの外部キー取得は利用できません sqlstate=%s error=%s",
                    state,
                    type(exc).__name__,
                )
                odbc_supported = False
        finally:
            cursor.close()

    relationships = list_relationships_dao(db_path)
    if table_name:
        name = validate_table_name(table_name)
        with readonly_connection(settings) as connection:
            cursor = connection.cursor()
            try:
                tables = _fetch_table_rows(cursor)
            finally:
                cursor.close()
        _find_table(
            [
                table
                for table in tables
                if table["table_type"].upper() in LOCAL_TABLE_TYPES | LINK_TABLE_TYPES
            ],
            name,
        )
        relationships = [
            rel
            for rel in relationships
            if rel["referencing_table"] == name or rel["referenced_table"] == name
        ]

    page = relationships[offset_n : offset_n + limit_n]
    truncated = offset_n + len(page) < len(relationships)
    result: dict[str, Any] = {
        "relationships": page,
        "total": len(relationships),
        "returned": len(page),
        "limit": limit_n,
        "offset": offset_n,
        "truncated": truncated,
        "source": "dao",
        "odbc_foreign_keys_supported": odbc_supported,
        "inferred": False,
    }
    if truncated:
        result["next_offset"] = offset_n + len(page)
        result["continue_hint"] = "続きは offset に next_offset を指定して再取得してください。"
    return result


def get_table_count(settings: Settings, table_name: str) -> dict[str, Any]:
    if not settings.db_allow_counts:
        raise database_error("COUNT_DISABLED")
    name, _table = _require_local_table(settings, table_name)
    sql = f"SELECT COUNT(*) FROM {quote_ident(name)}"
    with readonly_connection(settings) as connection:
        cursor = connection.cursor()
        try:
            cursor.execute(sql)
            row = cursor.fetchone()
        except DatabaseError:
            raise
        except Exception as exc:
            from jiin_mcp.database.connection import classify_odbc_error

            logger.warning("件数取得失敗 error=%s", type(exc).__name__)
            raise classify_odbc_error(exc) from None
        finally:
            cursor.close()
    if row is None or row[0] is None:
        raise database_error("INTERNAL_ERROR", "レコード件数を取得できませんでした。")
    return {"table_name": name, "record_count": int(row[0])}
