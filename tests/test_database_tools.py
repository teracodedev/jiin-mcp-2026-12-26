"""データベースMCPツールの単体テストと無効時の回帰。"""

import asyncio

import pytest
from fastmcp import Client

from jiin_mcp.server import create_server
from jiin_mcp.tools import database, system


def test_environment_tool_does_not_require_database() -> None:
    result = database.check_access_environment()
    assert result["status"] == "ok"
    data = result["data"]
    assert "python_version" in data
    assert "python_bits" in data
    assert "available_access_drivers" in data
    dumped = str(result)
    assert "JIIN_DB_PATH" not in dumped


def test_disabled_tools_return_structured_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIIN_DB_ENABLED", "false")
    for fn in (
        database.check_database_connection,
        database.get_database_overview,
        database.list_tables,
    ):
        result = fn()
        assert result["status"] == "error"
        assert result["error_code"] == "DATABASE_DISABLED"


def test_count_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIIN_DB_ENABLED", "true")
    monkeypatch.setenv("JIIN_DB_PATH", r"C:\dummy.mdb")
    monkeypatch.delenv("JIIN_DB_ALLOW_COUNTS", raising=False)
    result = database.get_table_count("門徒台帳")
    assert result["error_code"] == "COUNT_DISABLED"


def test_existing_tools_work_when_database_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIIN_DB_ENABLED", "false")
    assert system.ping()["status"] == "ok"
    assert system.get_server_info()["version"]
    assert system.echo("こんにちは") == "こんにちは"


def test_mcp_lists_database_tools_with_japanese_descriptions() -> None:
    async def run() -> None:
        async with Client(create_server()) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            assert "check_access_environment" in tools
            assert tools["list_tables"].description
            env = await client.call_tool("check_access_environment")
            assert env.structured_content is not None
            assert env.structured_content["status"] == "ok"
            disabled = await client.call_tool("check_database_connection")
            assert disabled.structured_content is not None
            # 既定では無効。環境によって結果は変わるが、既存ツールは成功する。
            ping = await client.call_tool("ping")
            assert ping.structured_content == {"status": "ok", "message": "pong"}

    asyncio.run(run())
