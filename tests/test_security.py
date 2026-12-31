"""セキュリティ要件の回帰テスト。"""

import asyncio
import logging

import pytest
from fastmcp import Client

from jiin_mcp.database.connection import build_connection_string
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.metadata import quote_ident, validate_table_name
from jiin_mcp.server import create_server
from jiin_mcp.tools import database, system

FORBIDDEN_TOOL_NAMES = {
    "execute_sql",
    "query",
    "run_sql",
    "insert",
    "update",
    "delete",
    "drop_table",
}


def test_no_arbitrary_sql_tool() -> None:
    async def run() -> None:
        async with Client(create_server()) as client:
            names = {tool.name for tool in await client.list_tools()}
            assert names.isdisjoint(FORBIDDEN_TOOL_NAMES)
            for tool in await client.list_tools():
                schema = tool.input_schema or {}
                properties = schema.get("properties", {})
                assert "sql" not in properties
                assert "query" not in properties
                assert "db_path" not in properties
                assert "path" not in properties
                assert "connection_string" not in properties

    asyncio.run(run())


def test_rejects_sql_fragments_in_table_name() -> None:
    for name in ("門徒;DROP TABLE x", "a' OR '1'='1", 'x"--', "MSysObjects"):
        with pytest.raises(DatabaseError):
            validate_table_name(name)


def test_quote_ident_escapes_brackets() -> None:
    assert quote_ident("門徒]台帳") == "[門徒]]台帳]"


def test_count_disabled_initially(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIIN_DB_ALLOW_COUNTS", "false")
    monkeypatch.setenv("JIIN_DB_ENABLED", "true")
    result = database.get_table_count("門徒台帳")
    assert result["error_code"] == "COUNT_DISABLED"


def test_connection_errors_do_not_break_system_tools(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIIN_DB_ENABLED", "true")
    monkeypatch.setenv("JIIN_DB_PATH", r"C:\missing\secret-temple.mdb")
    result = database.check_database_connection()
    assert result["status"] == "error"
    assert "secret-temple" not in str(result)
    assert "C:\\missing" not in str(result)
    assert system.ping()["message"] == "pong"


def test_responses_do_not_include_secrets() -> None:
    conn = build_connection_string(
        "Microsoft Access Driver (*.mdb, *.accdb)",
        r"C:\secret\temple.mdb",
    )
    env = database.check_access_environment()
    text = str(env)
    assert "PWD=" not in text
    assert "temple.mdb" not in text
    assert "READONLY=1" in conn


def test_logs_do_not_include_personal_data(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "門徒の氏名と住所"

    async def run() -> None:
        async with Client(create_server()) as client:
            await client.call_tool("echo", {"message": secret})
            await client.call_tool("describe_table", {"table_name": secret})

    with caplog.at_level(logging.INFO):
        asyncio.run(run())
    assert secret not in caplog.text
    assert "describe_table" in caplog.text


def test_tools_cannot_change_database_target() -> None:
    async def run() -> None:
        async with Client(create_server()) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            for name in (
                "check_database_connection",
                "get_database_overview",
                "list_tables",
                "describe_table",
            ):
                props = tools[name].input_schema.get("properties", {})
                assert "JIIN_DB_PATH" not in props
                assert "db_path" not in props

    asyncio.run(run())


def test_no_write_tools() -> None:
    write_tools = {
        "cancel_change_request",
        "prepare_create_household",
        "prepare_update_household",
        "prepare_create_family_member",
        "prepare_update_family_member",
        "prepare_register_deceased",
        "prepare_update_deceased",
        "prepare_register_payment",
        "prepare_correct_payment",
        "prepare_create_cemetery_plot",
        "prepare_update_cemetery_plot",
    }

    async def run() -> None:
        async with Client(create_server()) as client:
            names = {tool.name for tool in await client.list_tools()}
            assert "approve_change_request" not in names
            assert "execute_sql" not in names
            for tool in await client.list_tools():
                assert tool.annotations is not None
                if tool.name in write_tools:
                    assert tool.annotations.read_only_hint is False
                else:
                    assert tool.annotations.read_only_hint is True

    asyncio.run(run())
