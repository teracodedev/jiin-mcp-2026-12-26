"""書き込みトランザクション。DDLは実行しない。"""

from __future__ import annotations

import logging
from typing import Any

from jiin_mcp.database.connection import classify_odbc_error
from jiin_mcp.database.exceptions import database_error
from jiin_mcp.errors import app_error

logger = logging.getLogger("jiin_mcp.database")

_FORBIDDEN = (
    " drop ",
    " alter ",
    " create ",
    " truncate ",
    ";",
    " exec ",
    " execute ",
)


def ensure_dml(sql: str) -> str:
    stripped = sql.strip()
    lowered = f" {stripped.lower()} "
    if not (
        stripped.lower().startswith("insert")
        or stripped.lower().startswith("update")
        or stripped.lower().startswith("select")
    ):
        raise database_error("INTERNAL_ERROR", "許可されていないデータベース操作です。")
    if stripped.lower().startswith("delete"):
        raise database_error("INTERNAL_ERROR", "物理削除は許可されていません。")
    if any(token in lowered for token in _FORBIDDEN):
        raise database_error("INTERNAL_ERROR", "許可されていないデータベース操作です。")
    return stripped


def execute_dml(connection: Any, sql: str, params: tuple[Any, ...] | list[Any] = ()) -> int:
    safe_sql = ensure_dml(sql)
    cursor = connection.cursor()
    try:
        cursor.execute(safe_sql, tuple(params))
        if safe_sql.lower().startswith("select"):
            rows = cursor.fetchall()
            return len(rows)
        rowcount = cursor.rowcount
        return int(rowcount) if rowcount is not None and rowcount >= 0 else 0
    except Exception as exc:
        logger.warning("書き込みSQL失敗 error=%s", type(exc).__name__)
        raise classify_odbc_error(exc) from None
    finally:
        cursor.close()


def fetch_write_rows(
    connection: Any, sql: str, params: tuple[Any, ...] | list[Any] = ()
) -> list[dict[str, Any]]:
    safe_sql = ensure_dml(sql)
    if not safe_sql.lower().startswith("select"):
        raise database_error("INTERNAL_ERROR", "許可されていないデータベース操作です。")
    cursor = connection.cursor()
    try:
        cursor.execute(safe_sql, tuple(params))
        columns = [item[0] for item in cursor.description or []]
        rows = cursor.fetchall()
        return [{columns[index]: row[index] for index in range(len(columns))} for row in rows]
    except Exception as exc:
        logger.warning("書き込み確認失敗 error=%s", type(exc).__name__)
        raise classify_odbc_error(exc) from None
    finally:
        cursor.close()


def last_autonumber(connection: Any) -> int:
    rows = fetch_write_rows(connection, "SELECT @@IDENTITY AS new_id")
    if not rows or rows[0].get("new_id") is None:
        raise app_error("TRANSACTION_FAILED", "採番結果を確認できませんでした。")
    return int(rows[0]["new_id"])


def commit(connection: Any) -> None:
    try:
        connection.commit()
    except Exception as exc:
        logger.warning("コミット失敗 error=%s", type(exc).__name__)
        raise app_error("COMMIT_STATUS_UNKNOWN") from None


def rollback(connection: Any) -> None:
    try:
        connection.rollback()
    except Exception as exc:
        logger.error("ロールバック失敗 error=%s", type(exc).__name__)
        raise app_error("ROLLBACK_FAILED") from None
