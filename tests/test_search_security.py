"""検索機能のセキュリティテスト。"""

import asyncio
import logging

import pytest
from fastmcp import Client

from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.query import ensure_select
from jiin_mcp.server import create_server
from jiin_mcp.tools import members
from jiin_mcp.utils.normalization import escape_access_like


def test_search_tools_are_listed_and_read_only() -> None:
    async def run() -> None:
        async with Client(create_server()) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            for name in (
                "search_members",
                "get_member",
                "get_household",
                "list_household_members",
                "search_deceased",
                "get_deceased",
                "search_memorial_services",
                "get_memorial_schedule",
            ):
                assert name in tools
                assert tools[name].annotations is not None
                assert tools[name].annotations.read_only_hint is True
                props = tools[name].input_schema.get("properties", {})
                assert "sql" not in props
                assert "db_path" not in props

    asyncio.run(run())


def test_select_guard_rejects_writes() -> None:
    for sql in (
        "DELETE FROM [UTB001_戸主]",
        "SELECT * FROM [UTB001_戸主]; DROP TABLE x",
        "UPDATE [UTB001_戸主] SET [氏名]='x'",
    ):
        try:
            ensure_select(sql)
            raise AssertionError(sql)
        except DatabaseError:
            pass


def test_wildcard_injection_is_escaped() -> None:
    assert "[%]" in escape_access_like("%")
    assert "[_]" in escape_access_like("_")


def test_search_logs_do_not_include_personal_data(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "秘密の門徒氏名"

    async def run() -> None:
        async with Client(create_server()) as client:
            await client.call_tool("search_members", {"name": secret})

    with caplog.at_level(logging.INFO):
        asyncio.run(run())
    assert secret not in caplog.text
    assert "search_members" in caplog.text


def test_error_response_hides_personal_data() -> None:
    result = members.search_members(name="秘密の門徒氏名")
    text = str(result)
    assert "秘密の門徒氏名" not in text
    assert result["status"] == "error"
