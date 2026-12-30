"""読み取り専用のAccess接続。接続オブジェクトはリクエスト間で共有しない。"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.diagnostics import select_driver
from jiin_mcp.database.exceptions import DatabaseError, database_error
from jiin_mcp.database.validation import validate_mdb_path

logger = logging.getLogger("jiin_mcp.database")

_ACCESS_LOCK = threading.RLock()
_POOLING_DISABLED = False


def disable_pooling() -> None:
    """ODBC接続プールを無効化する。ロックファイルの残留を避ける。"""
    global _POOLING_DISABLED
    if _POOLING_DISABLED:
        return
    try:
        import pyodbc
    except ImportError:
        return
    pyodbc.pooling = False
    _POOLING_DISABLED = True


def odbc_brace(value: str) -> str:
    return "{" + value.replace("}", "}}") + "}"


def build_connection_string(driver: str, db_path: str) -> str:
    """読み取り専用・非排他の接続文字列を構築する。パスワードは含めない。

    Microsoft Access Driver は DBQ を波括弧で囲むとファイル名不正になるため、
    パスはそのまま渡し、区切り文字を含むパスは事前に拒否する。
    """
    if any(ch in db_path for ch in ";{}"):
        raise database_error(
            "INVALID_DATABASE", "データベースパスに使用できない文字が含まれています。"
        )
    return f"DRIVER={odbc_brace(driver)};DBQ={db_path};READONLY=1;EXCLUSIVE=0;"


def _sqlstate(exc: BaseException) -> str:
    args = getattr(exc, "args", ())
    if args and isinstance(args[0], str) and len(args[0]) >= 5:
        return args[0][:5]
    return ""


def classify_odbc_error(exc: BaseException) -> DatabaseError:
    state = _sqlstate(exc).upper()
    text = " ".join(str(part) for part in getattr(exc, "args", ())).lower()

    if state in {"IM002", "IM003"} or ("driver" in text and "not found" in text):
        return database_error("DRIVER_NOT_FOUND")
    if "architecture" in text or " im014" in text or state == "IM014":
        return database_error("DRIVER_INCOMPATIBLE")
    if any(
        token in text
        for token in (
            "password",
            "パスワード",
            "not a valid password",
        )
    ):
        return database_error("PASSWORD_REQUIRED")
    if any(
        token in text
        for token in (
            "lock",
            "locked",
            "exclusiv",
            "already opened",
            "ロック",
            "排他",
            "使用されています",
        )
    ):
        return database_error("DATABASE_LOCKED")
    if any(token in text for token in ("permission", "denied", "アクセス", "権限", "read-only")):
        # read-only here may mean the media is read-only and ldb cannot be created
        if "lock" in text or "ldb" in text:
            return database_error("DATABASE_LOCKED")
        return database_error("PERMISSION_DENIED")
    if state in {"HYT00", "HYT01"} or "timeout" in text or "タイムアウト" in text:
        return database_error("TIMEOUT")
    if "ファイル名が正しくありません" in text or "not a valid path" in text:
        return database_error("INVALID_DATABASE")
    if state == "IM001":
        return database_error("UNSUPPORTED_FEATURE")
    return database_error("CONNECTION_FAILED")


def _read_only_verified(connection: Any) -> bool:
    try:
        import pyodbc

        value = connection.getinfo(pyodbc.SQL_DATA_SOURCE_READ_ONLY)
    except Exception:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().upper() in {"Y", "YES", "TRUE", "1"}
    return False


def require_database_settings(settings: Settings) -> None:
    if not settings.db_enabled:
        raise database_error("DATABASE_DISABLED")
    if not settings.db_path:
        raise database_error("DATABASE_NOT_CONFIGURED")


@contextmanager
def readonly_connection(settings: Settings) -> Iterator[Any]:
    """検証済みの .mdb へ読み取り専用で接続し、終了時に必ず解放する。"""
    require_database_settings(settings)
    disable_pooling()

    try:
        import pyodbc
    except ImportError:
        raise database_error("DRIVER_NOT_FOUND", "pyodbcがインストールされていません。") from None

    driver = select_driver(settings)
    if driver is None:
        raise database_error("DRIVER_NOT_FOUND")

    db_path = validate_mdb_path(settings.db_path)
    conn_str = build_connection_string(driver, str(db_path))

    acquired = _ACCESS_LOCK.acquire(timeout=settings.db_timeout)
    if not acquired:
        raise database_error("TIMEOUT")

    connection = None
    logger.info("接続開始")
    try:
        try:
            connection = pyodbc.connect(
                conn_str,
                timeout=settings.db_timeout,
                autocommit=True,
                readonly=True,
            )
        except Exception as exc:
            logger.warning("接続失敗 error=%s sqlstate=%s", type(exc).__name__, _sqlstate(exc))
            raise classify_odbc_error(exc) from None

        try:
            connection.timeout = settings.db_timeout
        except Exception:
            logger.info("クエリタイムアウトはドライバーで設定できませんでした")

        if not _read_only_verified(connection):
            raise database_error("READ_ONLY_NOT_VERIFIED")

        yield connection
    finally:
        if connection is not None:
            try:
                connection.close()
            except Exception:
                logger.warning("接続解放に失敗しました")
        _ACCESS_LOCK.release()
        logger.info("接続終了")


def check_connection(settings: Settings) -> dict[str, Any]:
    driver = select_driver(settings)
    with readonly_connection(settings) as connection:
        dbms = None
        try:
            import pyodbc

            dbms = connection.getinfo(pyodbc.SQL_DBMS_NAME)
        except Exception:
            dbms = "ACCESS"
        return {
            "connected": True,
            "database_type": "Microsoft Access",
            "file_format": "mdb",
            "read_only": True,
            "driver": driver,
            "dbms_name": dbms if isinstance(dbms, str) else "ACCESS",
        }
