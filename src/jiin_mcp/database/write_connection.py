"""書き込み専用のAccess接続。読み取り専用接続とは完全に分離する。"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.connection import (
    classify_odbc_error,
    disable_pooling,
    odbc_brace,
)
from jiin_mcp.database.diagnostics import select_driver
from jiin_mcp.database.exceptions import database_error
from jiin_mcp.database.file_identity import assert_distinct_databases, resolve_mdb, same_file
from jiin_mcp.errors import app_error

logger = logging.getLogger("jiin_mcp.database")

_WRITE_LOCK = threading.RLock()
_WRITE_CONNECTION_OPEN = False


def build_write_connection_string(driver: str, db_path: str) -> str:
    if any(ch in db_path for ch in ";{}"):
        raise database_error(
            "INVALID_DATABASE", "データベースパスに使用できない文字が含まれています。"
        )
    return f"DRIVER={odbc_brace(driver)};DBQ={db_path};READONLY=0;EXCLUSIVE=0;"


def write_target_path(settings: Settings) -> Path:
    if settings.write_mode == "test":
        if not settings.test_db_path:
            raise app_error("WRITE_MODE_INVALID", "検証用データベースが設定されていません。")
        if settings.db_path:
            assert_distinct_databases(settings.db_path, settings.test_db_path)
        return resolve_mdb(settings.test_db_path)
    if settings.write_mode in {"preview", "production", "disabled"}:
        if not settings.db_path:
            raise database_error("DATABASE_NOT_CONFIGURED")
        return resolve_mdb(settings.db_path)
    raise app_error("WRITE_MODE_INVALID")


def _require_primary_database(settings: Settings) -> Path:
    if not settings.db_path:
        raise database_error("DATABASE_NOT_CONFIGURED")
    return resolve_mdb(settings.db_path)


def read_settings_for_write(settings: Settings) -> Settings:
    from dataclasses import replace

    target = write_target_path(settings)
    return replace(settings, db_enabled=True, db_path=str(target))


def assert_write_target_allowed(settings: Settings) -> Path:
    if not settings.write_enabled:
        raise app_error("WRITE_DISABLED")
    if settings.write_mode == "disabled":
        raise app_error("WRITE_DISABLED")
    if settings.write_mode == "preview":
        raise app_error("WRITE_DISABLED", "previewモードではデータベースへ書き込みません。")
    if settings.write_mode == "production":
        return _require_primary_database(settings)
    if settings.write_mode != "test":
        raise app_error("WRITE_MODE_INVALID")
    target = write_target_path(settings)
    if settings.db_path:
        primary = resolve_mdb(settings.db_path)
        if same_file(primary, target):
            raise app_error(
                "PRODUCTION_WRITE_NOT_ALLOWED",
                "検証用データベースが参照用データベースと同一のため書き込みを拒否しました。",
            )
    return target


@contextmanager
def write_connection(settings: Settings) -> Iterator[Any]:
    """承認済みの書き込み処理だけが使用する。グローバル接続は保持しない。"""
    global _WRITE_CONNECTION_OPEN
    target = assert_write_target_allowed(settings)
    disable_pooling()

    try:
        import pyodbc
    except ImportError:
        raise database_error("DRIVER_NOT_FOUND", "pyodbcがインストールされていません。") from None

    driver = select_driver(settings)
    if driver is None:
        raise database_error("DRIVER_NOT_FOUND")

    conn_str = build_write_connection_string(driver, str(target))
    acquired = _WRITE_LOCK.acquire(timeout=settings.db_timeout)
    if not acquired:
        raise database_error("TIMEOUT")

    connection = None
    logger.info("書き込み接続開始")
    try:
        if _WRITE_CONNECTION_OPEN:
            raise app_error("TRANSACTION_FAILED", "同時書き込みは許可されていません。")
        try:
            connection = pyodbc.connect(
                conn_str,
                timeout=settings.db_timeout,
                autocommit=False,
                readonly=False,
            )
        except Exception as exc:
            logger.warning("書き込み接続失敗 error=%s", type(exc).__name__)
            raise classify_odbc_error(exc) from None

        try:
            connection.timeout = settings.db_timeout
        except Exception:
            logger.info("書き込みクエリのタイムアウトはドライバーで設定できませんでした")

        _WRITE_CONNECTION_OPEN = True
        yield connection
    finally:
        _WRITE_CONNECTION_OPEN = False
        if connection is not None:
            try:
                connection.close()
            except Exception:
                logger.warning("書き込み接続の解放に失敗しました")
        _WRITE_LOCK.release()
        logger.info("書き込み接続終了")
