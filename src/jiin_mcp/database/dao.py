"""DAOによる読み取り専用メタデータ取得。レコード内容は読まない。"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from jiin_mcp.database.connection import _ACCESS_LOCK
from jiin_mcp.database.exceptions import DatabaseError, database_error

logger = logging.getLogger("jiin_mcp.database")

# DAO Relation.Attributes
DB_RELATION_DONT_ENFORCE = 0x2
DB_RELATION_UPDATE_CASCADE = 0x100
DB_RELATION_DELETE_CASCADE = 0x1000

# DAO Field.Attributes
DB_AUTO_INCR_FIELD = 0x10

DAO_PROG_IDS = ("DAO.DBEngine.120", "DAO.DBEngine.36")


def dao_available() -> bool:
    try:
        import pythoncom  # noqa: F401
        import win32com.client  # noqa: F401
    except ImportError:
        return False
    return True


def _open_engine() -> Any:
    import win32com.client

    for prog_id in DAO_PROG_IDS:
        try:
            return win32com.client.Dispatch(prog_id)
        except Exception as exc:
            logger.info("DAOエンジンを利用できません prog=%s error=%s", prog_id, type(exc).__name__)
    raise database_error(
        "UNSUPPORTED_FEATURE",
        "DAOによるメタデータ取得を利用できません。",
    )


@contextmanager
def dao_database(db_path: Path) -> Iterator[Any]:
    import pythoncom

    acquired = _ACCESS_LOCK.acquire(timeout=10)
    if not acquired:
        raise database_error("TIMEOUT")
    engine = None
    database = None
    initialized = False
    try:
        pythoncom.CoInitialize()
        initialized = True
        engine = _open_engine()
        # Options=False: 共有, ReadOnly=True
        database = engine.OpenDatabase(str(db_path), False, True)
        yield database
    except DatabaseError:
        raise
    except Exception as exc:
        from jiin_mcp.database.connection import classify_odbc_error

        logger.warning("DAO処理失敗 error=%s", type(exc).__name__)
        raise classify_odbc_error(exc) from None
    finally:
        if database is not None:
            try:
                database.Close()
            except Exception:
                logger.warning("DAO接続の解放に失敗しました")
        del engine
        if initialized:
            pythoncom.CoUninitialize()
        _ACCESS_LOCK.release()


def get_primary_keys_dao(db_path: Path, table_name: str) -> dict[str, Any]:
    if not dao_available():
        raise database_error(
            "UNSUPPORTED_FEATURE",
            "主キー情報の取得に必要なDAOを利用できません。",
        )

    with dao_database(db_path) as database:
        try:
            table = database.TableDefs.Item(table_name)
        except Exception:
            raise database_error("TABLE_NOT_FOUND") from None

        connect = str(getattr(table, "Connect", "") or "")
        if connect:
            raise database_error(
                "UNSUPPORTED_FEATURE",
                "リンクテーブルの主キー情報は取得しません。",
            )

        for index in table.Indexes:
            if bool(index.Primary):
                columns = [str(field.Name) for field in index.Fields]
                return {
                    "supported": True,
                    "exists": True,
                    "primary_key_name": str(index.Name),
                    "columns": [
                        {"name": name, "ordinal": position}
                        for position, name in enumerate(columns, start=1)
                    ],
                }
        return {
            "supported": True,
            "exists": False,
            "primary_key_name": None,
            "columns": [],
        }


def list_relationships_dao(db_path: Path) -> list[dict[str, Any]]:
    if not dao_available():
        raise database_error(
            "UNSUPPORTED_FEATURE",
            "リレーション情報の取得に必要なDAOを利用できません。"
            "Access ODBCドライバーは SQLForeignKeys に対応していません。",
        )

    relationships: list[dict[str, Any]] = []
    with dao_database(db_path) as database:
        for relation in database.Relations:
            pk_table = str(relation.Table)
            fk_table = str(relation.ForeignTable)
            if pk_table.lower().startswith("msys") or fk_table.lower().startswith("msys"):
                continue
            attrs = int(relation.Attributes)
            columns = []
            for position, field in enumerate(relation.Fields, start=1):
                columns.append(
                    {
                        "ordinal": position,
                        "referenced_column": str(field.Name),
                        "referencing_column": str(field.ForeignName),
                    }
                )
            relationships.append(
                {
                    "name": str(relation.Name),
                    "referencing_table": fk_table,
                    "referenced_table": pk_table,
                    "columns": columns,
                    "referential_integrity": not bool(attrs & DB_RELATION_DONT_ENFORCE),
                    "cascade_update": bool(attrs & DB_RELATION_UPDATE_CASCADE),
                    "cascade_delete": bool(attrs & DB_RELATION_DELETE_CASCADE),
                    "source": "dao",
                }
            )
    relationships.sort(key=lambda item: (item["name"], item["referencing_table"]))
    return relationships


# DAO Field.Type
_DAO_TYPE_NAMES = {
    1: "BIT",
    2: "BYTE",
    3: "SMALLINT",
    4: "INTEGER",
    5: "CURRENCY",
    6: "REAL",
    7: "DOUBLE",
    8: "DATETIME",
    9: "BINARY",
    10: "VARCHAR",
    11: "LONGBINARY",
    12: "LONGCHAR",
    15: "GUID",
    16: "BIGINT",
    17: "VARBINARY",
    18: "CHAR",
    19: "NUMERIC",
    20: "DECIMAL",
    21: "FLOAT",
    22: "TIME",
    23: "TIMESTAMP",
}


def describe_columns_dao(db_path: Path, table_name: str) -> list[dict[str, Any]] | None:
    """SQLColumns を使わず、DAO の Field 定義だけを返す。レコードは読まない。"""
    if not dao_available():
        return None
    try:
        with dao_database(db_path) as database:
            try:
                table = database.TableDefs.Item(table_name)
            except Exception:
                raise database_error("TABLE_NOT_FOUND") from None
            connect = str(getattr(table, "Connect", "") or "")
            if connect:
                raise database_error(
                    "UNSUPPORTED_FEATURE",
                    "リンクテーブルのメタデータは安全のため取得しません。",
                )
            columns: list[dict[str, Any]] = []
            for ordinal, field in enumerate(table.Fields, start=1):
                type_code = int(field.Type)
                type_name = _DAO_TYPE_NAMES.get(type_code)
                auto = bool(int(field.Attributes) & DB_AUTO_INCR_FIELD)
                if auto and type_name == "INTEGER":
                    type_name = "COUNTER"
                size = None
                try:
                    size = int(field.Size)
                except Exception:
                    size = None
                nullable = None
                try:
                    nullable = bool(field.Required) is False
                except Exception:
                    nullable = None
                decimal_digits = 4 if type_name == "CURRENCY" else (0 if type_name else None)
                columns.append(
                    {
                        "name": str(field.Name),
                        "type": type_name,
                        "ordinal": ordinal,
                        "size": size,
                        "decimal_digits": decimal_digits,
                        "nullable": nullable,
                        "auto_number": auto,
                    }
                )
            return columns
    except DatabaseError:
        raise
    except Exception:
        logger.info("DAOによるカラム定義取得を省略しました")
        return None


def autonumber_columns_dao(db_path: Path, table_name: str) -> set[str] | None:
    if not dao_available():
        return None
    try:
        with dao_database(db_path) as database:
            table = database.TableDefs.Item(table_name)
            names: set[str] = set()
            for field in table.Fields:
                if int(field.Attributes) & DB_AUTO_INCR_FIELD:
                    names.add(str(field.Name))
            return names
    except Exception:
        logger.info("DAOによるオートナンバー判定を省略しました")
        return None
