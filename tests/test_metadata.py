"""メタデータ取得の単体テスト。接続層をモックする。"""

from typing import Any
from unittest.mock import MagicMock

import pytest

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.metadata import (
    describe_table,
    get_indexes,
    get_primary_keys,
    get_relationships,
    list_tables,
    validate_table_name,
)


class Row:
    def __init__(self, **kwargs: Any) -> None:
        self.__dict__.update(kwargs)


class FakeCursor:
    def __init__(self) -> None:
        self.closed = False

    def tables(self) -> list[Row]:
        return [
            Row(table_name="MSysObjects", table_type="SYSTEM TABLE", remarks=None),
            Row(table_name="門徒台帳", table_type="TABLE", remarks=None),
            Row(table_name="過去帳", table_type="TABLE", remarks=None),
            Row(table_name="リンク先", table_type="LINK", remarks=None),
            Row(table_name="一覧クエリ", table_type="VIEW", remarks=None),
            Row(table_name="~tmp", table_type="TABLE", remarks=None),
        ]

    def columns(self, table: str) -> list[Row]:
        assert table == "門徒台帳"
        return [
            Row(
                column_name="門徒ID",
                type_name="COUNTER",
                column_size=10,
                decimal_digits=0,
                nullable=0,
                ordinal_position=1,
                num_prec_radix=10,
            ),
            Row(
                column_name="氏名",
                type_name="VARCHAR",
                column_size=100,
                decimal_digits=None,
                nullable=1,
                ordinal_position=2,
                num_prec_radix=None,
            ),
        ]

    def statistics(self, table: str, unique: bool = False) -> list[Row]:
        return [
            Row(
                index_name=None,
                column_name=None,
                non_unique=None,
                ordinal_position=None,
                type=0,
                asc_or_desc=None,
            ),
            Row(
                index_name="PrimaryKey",
                column_name="門徒ID",
                non_unique=0,
                ordinal_position=1,
                type=3,
                asc_or_desc="A",
            ),
        ]

    def foreignKeys(self, *args: object, **kwargs: object) -> None:
        raise Exception("IM001", "SQLForeignKeys")

    def close(self) -> None:
        self.closed = True


class FakeConn:
    def cursor(self) -> FakeCursor:
        return FakeCursor()


@pytest.fixture
def settings() -> Settings:
    return Settings(db_enabled=True, db_path=r"C:\dummy.mdb")


@pytest.fixture
def mock_db(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "jiin_mcp.database.metadata.readonly_connection",
        lambda settings: _ctx(FakeConn()),
    )
    monkeypatch.setattr(
        "jiin_mcp.database.metadata.validate_mdb_path",
        lambda raw: __import__("pathlib").Path(r"C:\dummy.mdb"),
    )
    monkeypatch.setattr(
        "jiin_mcp.database.metadata.get_primary_keys_dao",
        lambda path, table: {
            "supported": True,
            "exists": True,
            "primary_key_name": "PrimaryKey",
            "columns": [{"name": "門徒ID", "ordinal": 1}],
        },
    )
    monkeypatch.setattr(
        "jiin_mcp.database.metadata.list_relationships_dao",
        lambda path: [
            {
                "name": "FK_過去帳_門徒",
                "referencing_table": "過去帳",
                "referenced_table": "門徒台帳",
                "columns": [
                    {
                        "ordinal": 1,
                        "referenced_column": "門徒ID",
                        "referencing_column": "門徒ID",
                    }
                ],
                "referential_integrity": True,
                "cascade_update": False,
                "cascade_delete": False,
                "source": "dao",
            }
        ],
    )
    monkeypatch.setattr(
        "jiin_mcp.database.metadata.autonumber_columns_dao",
        lambda path, table: {"門徒ID"},
    )
    monkeypatch.setattr(
        "jiin_mcp.database.metadata.describe_columns_dao",
        lambda path, table: (
            [
                {
                    "name": "門徒ID",
                    "type": "COUNTER",
                    "ordinal": 1,
                    "size": 10,
                    "decimal_digits": 0,
                    "nullable": False,
                    "auto_number": True,
                },
                {
                    "name": "氏名",
                    "type": "VARCHAR",
                    "ordinal": 2,
                    "size": 100,
                    "decimal_digits": None,
                    "nullable": True,
                    "auto_number": False,
                },
            ]
            if table == "門徒台帳"
            else None
        ),
    )


class _ctx:
    def __init__(self, conn: FakeConn) -> None:
        self.conn = conn

    def __enter__(self) -> FakeConn:
        return self.conn

    def __exit__(self, *args: object) -> None:
        return None


def test_list_tables_excludes_system_and_temp(settings: Settings, mock_db: None) -> None:
    result = list_tables(settings)
    names = [item["name"] for item in result["tables"]]
    assert names == ["リンク先", "過去帳", "門徒台帳"]
    assert "MSysObjects" not in names
    assert "~tmp" not in names
    link = next(item for item in result["tables"] if item["name"] == "リンク先")
    assert link["is_link"] is True
    assert "connect" not in link


def test_list_tables_japanese_filter_and_pagination(settings: Settings, mock_db: None) -> None:
    filtered = list_tables(settings, name_filter="門徒")
    assert filtered["total"] == 1
    assert filtered["tables"][0]["name"] == "門徒台帳"
    page = list_tables(settings, limit=1, offset=0)
    assert page["returned"] == 1
    assert page["truncated"] is True
    assert page["next_offset"] == 1


def test_describe_table_japanese_columns(settings: Settings, mock_db: None) -> None:
    result = describe_table(settings, "門徒台帳")
    assert result["column_count"] == 2
    assert result["columns"][0]["name"] == "門徒ID"
    assert result["columns"][0]["primary_key"] is True
    assert result["columns"][1]["name"] == "氏名"
    assert "sample" not in result


def test_describe_rejects_link_table(settings: Settings, mock_db: None) -> None:
    with pytest.raises(DatabaseError) as exc:
        describe_table(settings, "リンク先")
    assert exc.value.error_code == "UNSUPPORTED_FEATURE"


def test_primary_and_composite_keys(settings: Settings, mock_db: None) -> None:
    result = get_primary_keys(settings, "門徒台帳")
    assert result["exists"] is True
    assert result["columns"][0]["name"] == "門徒ID"


def test_indexes(settings: Settings, mock_db: None) -> None:
    result = get_indexes(settings, "門徒台帳")
    assert result["supported"] is True
    assert result["indexes"][0]["primary_key"] is True


def test_relationships(settings: Settings, mock_db: None) -> None:
    result = get_relationships(settings)
    assert result["inferred"] is False
    assert result["relationships"][0]["name"] == "FK_過去帳_門徒"
    filtered = get_relationships(settings, table_name="過去帳")
    assert filtered["total"] == 1


def test_missing_table(settings: Settings, mock_db: None) -> None:
    with pytest.raises(DatabaseError) as exc:
        describe_table(settings, "存在しない")
    assert exc.value.error_code == "TABLE_NOT_FOUND"


def test_invalid_table_name() -> None:
    with pytest.raises(DatabaseError) as exc:
        validate_table_name("門徒;DROP")
    assert exc.value.error_code == "INVALID_TABLE_NAME"
    with pytest.raises(DatabaseError) as exc:
        validate_table_name("MSysObjects")
    assert exc.value.error_code == "INVALID_TABLE_NAME"


def test_unsupported_indexes(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    cursor = FakeCursor()

    def boom(*args: object, **kwargs: object) -> None:
        raise Exception("IM001", "SQLStatistics")

    cursor.statistics = boom  # type: ignore[method-assign]
    conn = MagicMock()
    conn.cursor.return_value = cursor
    monkeypatch.setattr(
        "jiin_mcp.database.metadata.readonly_connection",
        lambda settings: _ctx(conn),  # type: ignore[arg-type]
    )
    monkeypatch.setattr(
        "jiin_mcp.database.metadata.validate_mdb_path",
        lambda raw: __import__("pathlib").Path(r"C:\dummy.mdb"),
    )
    monkeypatch.setattr(
        "jiin_mcp.database.metadata.get_primary_keys_dao",
        lambda path, table: {
            "supported": True,
            "exists": False,
            "primary_key_name": None,
            "columns": [],
        },
    )
    result = get_indexes(settings, "門徒台帳")
    assert result["supported"] is False
    assert result["indexes"] is None
