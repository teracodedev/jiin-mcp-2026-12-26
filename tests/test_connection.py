"""Access接続の単体テスト。実データベースがなくてもモックで実行する。"""

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from conftest import write_jet_mdb

from jiin_mcp.config import ConfigError, Settings
from jiin_mcp.database.connection import (
    build_connection_string,
    check_connection,
    readonly_connection,
)
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.tools import database


def _settings(**overrides: object) -> Settings:
    values: dict[str, Any] = {
        "db_enabled": True,
        "db_path": "C:\\dummy.mdb",
        "db_driver": "auto",
        "db_timeout": 10,
        "db_allow_counts": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_connection_string_is_read_only_and_not_exclusive() -> None:
    conn = build_connection_string(
        "Microsoft Access Driver (*.mdb, *.accdb)",
        r"C:\data\検証 用.mdb",
    )
    assert "READONLY=1" in conn
    assert "EXCLUSIVE=0" in conn
    assert "PWD=" not in conn
    assert "検証 用.mdb" in conn
    assert "DBQ={" not in conn


def test_connection_string_rejects_separator_in_path() -> None:
    with pytest.raises(DatabaseError) as exc:
        build_connection_string("Microsoft Access Driver (*.mdb)", r"C:\data\a;b.mdb")
    assert exc.value.error_code == "INVALID_DATABASE"


def test_disabled_database(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIIN_DB_ENABLED", "false")
    result = database.check_database_connection()
    assert result["status"] == "error"
    assert result["error_code"] == "DATABASE_DISABLED"


def test_path_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIIN_DB_ENABLED", "true")
    monkeypatch.setenv("JIIN_DB_PATH", "")
    result = database.check_database_connection()
    assert result["error_code"] == "DATABASE_NOT_CONFIGURED"


def test_missing_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("JIIN_DB_ENABLED", "true")
    monkeypatch.setenv("JIIN_DB_PATH", str(tmp_path / "missing.mdb"))
    result = database.check_database_connection()
    assert result["error_code"] == "DATABASE_NOT_FOUND"


def test_invalid_format(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "sample.accdb"
    path.write_bytes(b"x")
    monkeypatch.setenv("JIIN_DB_ENABLED", "true")
    monkeypatch.setenv("JIIN_DB_PATH", str(path))
    result = database.check_database_connection()
    assert result["error_code"] == "INVALID_FILE_FORMAT"


def test_driver_not_found(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = write_jet_mdb(tmp_path / "sample.mdb")
    monkeypatch.setattr("jiin_mcp.database.connection.select_driver", lambda settings: None)
    settings = _settings(db_path=str(path))
    with pytest.raises(DatabaseError) as exc, readonly_connection(settings):
        pass
    assert exc.value.error_code == "DRIVER_NOT_FOUND"


def test_selects_driver_when_multiple_exist() -> None:
    from jiin_mcp.database.diagnostics import select_driver

    selected = select_driver(
        Settings(),
        [
            "Microsoft Access Driver (*.mdb)",
            "Microsoft Access Driver (*.mdb, *.accdb)",
        ],
    )
    assert selected == "Microsoft Access Driver (*.mdb, *.accdb)"


def test_connection_failure(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = write_jet_mdb(tmp_path / "sample.mdb")
    monkeypatch.setattr(
        "jiin_mcp.database.connection.select_driver",
        lambda settings: "Microsoft Access Driver (*.mdb, *.accdb)",
    )

    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("odbc failed")

    fake = MagicMock()
    fake.connect.side_effect = boom
    fake.pooling = True
    monkeypatch.setitem(__import__("sys").modules, "pyodbc", fake)
    # connection.py imports pyodbc inside functions after disable_pooling imports it.
    import jiin_mcp.database.connection as connection_mod

    monkeypatch.setattr(connection_mod, "select_driver", lambda settings: "drv")
    settings = _settings(db_path=str(path))

    class FakePyodbc:
        pooling = True
        Error = Exception

        @staticmethod
        def connect(*args: object, **kwargs: object) -> None:
            raise Exception("HY000", "connect failed")

    monkeypatch.setattr(
        "jiin_mcp.database.diagnostics.list_odbc_drivers",
        lambda: ["Microsoft Access Driver (*.mdb, *.accdb)"],
    )

    import builtins

    real_import = builtins.__import__

    def fake_import(name: str, *args: object, **kwargs: object) -> Any:
        if name == "pyodbc":
            return FakePyodbc
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(DatabaseError) as exc, readonly_connection(settings):
        pass
    assert exc.value.error_code == "CONNECTION_FAILED"


def test_locked_database_classification() -> None:
    from jiin_mcp.database.connection import classify_odbc_error

    err = classify_odbc_error(Exception("HY000", "Could not lock file"))
    assert err.error_code == "DATABASE_LOCKED"


def test_read_only_not_verified(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = write_jet_mdb(tmp_path / "sample.mdb")
    settings = _settings(db_path=str(path))
    closed = {"value": False}

    class FakeCursor:
        def close(self) -> None:
            return None

    class FakeConn:
        timeout = 0

        def getinfo(self, info: int) -> bool:
            return False

        def close(self) -> None:
            closed["value"] = True

        def cursor(self) -> FakeCursor:
            return FakeCursor()

    class FakePyodbc:
        pooling = True
        SQL_DATA_SOURCE_READ_ONLY = 25

        @staticmethod
        def connect(*args: object, **kwargs: object) -> FakeConn:
            return FakeConn()

        @staticmethod
        def drivers() -> list[str]:
            return ["Microsoft Access Driver (*.mdb, *.accdb)"]

    monkeypatch.setattr(
        "jiin_mcp.database.connection.select_driver",
        lambda settings: "Microsoft Access Driver (*.mdb, *.accdb)",
    )

    import builtins

    real_import = builtins.__import__

    def fake_import(name: str, *args: object, **kwargs: object) -> Any:
        if name == "pyodbc":
            return FakePyodbc
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(DatabaseError) as exc, readonly_connection(settings):
        pass
    assert exc.value.error_code == "READ_ONLY_NOT_VERIFIED"
    assert closed["value"] is True


def test_successful_connection_releases_resources(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = write_jet_mdb(tmp_path / "sample.mdb")
    settings = _settings(db_path=str(path))
    closed = {"value": False}

    class FakeConn:
        timeout = 0

        def getinfo(self, info: int) -> object:
            if info == 25:
                return True
            return "ACCESS"

        def close(self) -> None:
            closed["value"] = True

    class FakePyodbc:
        pooling = True
        SQL_DATA_SOURCE_READ_ONLY = 25
        SQL_DBMS_NAME = 17

        @staticmethod
        def connect(*args: object, **kwargs: object) -> FakeConn:
            assert kwargs.get("readonly") is True
            return FakeConn()

    monkeypatch.setattr(
        "jiin_mcp.database.connection.select_driver",
        lambda settings: "Microsoft Access Driver (*.mdb, *.accdb)",
    )

    import builtins

    real_import = builtins.__import__

    def fake_import(name: str, *args: object, **kwargs: object) -> Any:
        if name == "pyodbc":
            return FakePyodbc
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    result = check_connection(settings)
    assert result["connected"] is True
    assert result["read_only"] is True
    assert closed["value"] is True
    assert "db_path" not in result


def test_invalid_driver_setting() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"JIIN_DB_DRIVER": "SQL Server"})
