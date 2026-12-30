"""明示された検証用 .mdb での統合テスト。既定ではスキップする。"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from jiin_mcp.config import Settings
from jiin_mcp.database.connection import check_connection, readonly_connection
from jiin_mcp.database.metadata import (
    describe_table,
    get_indexes,
    get_overview,
    get_primary_keys,
    get_relationships,
    get_table_count,
    list_tables,
)

TEST_MDB = os.environ.get("JIIN_TEST_MDB_PATH", "").strip()
pytestmark = pytest.mark.skipif(
    not TEST_MDB,
    reason="JIIN_TEST_MDB_PATH が未設定のため、実 .mdb 統合テストをスキップします。",
)


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def live_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    path = Path(TEST_MDB)
    monkeypatch.setenv("JIIN_DB_ENABLED", "true")
    monkeypatch.setenv("JIIN_DB_PATH", str(path))
    monkeypatch.setenv("JIIN_DB_DRIVER", "auto")
    monkeypatch.setenv("JIIN_DB_ALLOW_COUNTS", "true")
    return Settings.from_env()


def test_live_read_only_connection_does_not_change_file(live_settings: Settings) -> None:
    path = Path(live_settings.db_path)
    before = _hash(path)
    result = check_connection(live_settings)
    after = _hash(path)
    assert result["connected"] is True
    assert result["read_only"] is True
    assert result["file_format"] == "mdb"
    assert before == after
    assert str(path) not in str(result)


def test_live_metadata(live_settings: Settings) -> None:
    overview = get_overview(live_settings)
    assert overview["user_table_count"] >= 1
    tables = list_tables(live_settings)
    names = [item["name"] for item in tables["tables"]]
    assert names
    target = names[0]
    described = describe_table(live_settings, target)
    assert described["column_count"] >= 1
    pk = get_primary_keys(live_settings, target)
    assert pk["supported"] is True
    indexes = get_indexes(live_settings, target)
    assert "supported" in indexes
    rels = get_relationships(live_settings)
    assert rels["inferred"] is False
    count = get_table_count(live_settings, target)
    assert count["record_count"] >= 0


def test_live_connection_closed(live_settings: Settings) -> None:
    with readonly_connection(live_settings) as connection:
        cursor = connection.cursor()
        cursor.close()
    # 再利用できないこと（解放済み）を確認する。
    import pyodbc

    with pytest.raises(pyodbc.Error):
        connection.cursor()
