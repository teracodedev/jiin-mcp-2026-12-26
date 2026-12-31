"""許可されたSELECTだけを実行する。任意SQLは受け付けない。"""

from __future__ import annotations

import logging
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.connection import _sqlstate, classify_odbc_error, readonly_connection
from jiin_mcp.database.exceptions import database_error
from jiin_mcp.database.metadata import quote_ident
from jiin_mcp.database.schema_mapping import REQUIRED_TABLES

logger = logging.getLogger("jiin_mcp.database")

_FORBIDDEN_SQL = (
    " insert ",
    " update ",
    " delete ",
    " drop ",
    " alter ",
    " create ",
    " into ",
    ";",
)


def ensure_select(sql: str) -> str:
    stripped = sql.strip()
    lowered = f" {stripped.lower()} "
    if not stripped.lower().startswith("select"):
        raise database_error("INTERNAL_ERROR", "許可されていないデータベース操作です。")
    if any(token in lowered for token in _FORBIDDEN_SQL):
        raise database_error("INTERNAL_ERROR", "許可されていないデータベース操作です。")
    return stripped


def fetch_all(
    settings: Settings, sql: str, params: tuple[Any, ...] | list[Any] = ()
) -> list[dict[str, Any]]:
    safe_sql = ensure_select(sql)
    with readonly_connection(settings) as connection:
        cursor = connection.cursor()
        try:
            try:
                cursor.timeout = settings.query_timeout
            except Exception:
                logger.info("検索クエリのタイムアウトはドライバーで設定できませんでした")
            cursor.execute(safe_sql, tuple(params))
            columns = [item[0] for item in cursor.description or []]
            rows = cursor.fetchall()
        except Exception as exc:
            logger.warning("検索失敗 error=%s sqlstate=%s", type(exc).__name__, _sqlstate(exc))
            raise classify_odbc_error(exc) from None
        finally:
            cursor.close()
    results: list[dict[str, Any]] = []
    for row in rows:
        results.append({columns[index]: row[index] for index in range(len(columns))})
    return results


def fetch_one(
    settings: Settings, sql: str, params: tuple[Any, ...] | list[Any] = ()
) -> dict[str, Any] | None:
    rows = fetch_all(settings, sql, params)
    if not rows:
        return None
    return rows[0]


def table_columns(settings: Settings, table_name: str) -> set[str]:
    from jiin_mcp.database.schema_mapping import ALLOWED_METADATA_TABLES

    if table_name not in REQUIRED_TABLES and table_name not in ALLOWED_METADATA_TABLES:
        raise database_error("INTERNAL_ERROR", "許可されていないテーブルです。")
    with readonly_connection(settings) as connection:
        cursor = connection.cursor()
        try:
            # SQLColumns は列の説明文を読み込む際にドライバーが落ちることがあるため使わない。
            cursor.execute(f"SELECT * FROM {ident(table_name)} WHERE 1 = 0")
            names = {str(item[0]) for item in cursor.description or []}
        except Exception as exc:
            logger.warning(
                "カラム確認失敗 error=%s sqlstate=%s", type(exc).__name__, _sqlstate(exc)
            )
            raise classify_odbc_error(exc) from None
        finally:
            cursor.close()
    return names


def ident(name: str) -> str:
    return quote_ident(name)
