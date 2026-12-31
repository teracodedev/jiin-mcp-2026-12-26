import asyncio
import logging
import os
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from jiin_mcp import SERVER_NAME, __version__
from jiin_mcp.config import ConfigError, Settings, load_env_file
from jiin_mcp.server import create_server
from jiin_mcp.tools import system

JAPANESE = "こんにちは、善法寺です"


# --- 単体テスト ---


def test_version_matches_package() -> None:
    assert version("jiin-mcp") == __version__ == "0.5.0"


def test_ping() -> None:
    assert system.ping() == {"status": "ok", "message": "pong"}


def test_get_server_info() -> None:
    info = system.get_server_info()
    assert set(info) == {
        "name",
        "version",
        "status",
        "current_time",
        "write_enabled",
        "write_mode",
    }
    assert info["name"] == "Jiin MCP Server"
    assert info["version"] == "0.5.0"
    assert info["status"] == "running"
    assert info["write_enabled"] is False
    assert info["write_mode"] == "disabled"
    assert datetime.fromisoformat(info["current_time"]).tzinfo is not None


def test_echo_japanese() -> None:
    assert system.echo(JAPANESE) == JAPANESE


def test_echo_limit() -> None:
    limit = "あ" * system.ECHO_MAX_LENGTH
    assert system.echo(limit) == limit
    with pytest.raises(ToolError):
        system.echo(limit + "あ")


def test_settings_defaults() -> None:
    settings = Settings.from_env({})
    assert (settings.host, settings.port, settings.path) == ("127.0.0.1", 8000, "/mcp")
    assert settings.is_loopback
    assert settings.db_enabled is False
    assert settings.db_path == ""
    assert settings.db_driver == "auto"
    assert settings.db_allow_counts is False
    assert settings.search_enabled is False
    assert settings.member_search_enabled is False
    assert settings.deceased_search_enabled is False
    assert settings.memorial_search_enabled is False
    assert settings.allow_contact_details is False
    assert settings.search_default_limit == 10
    assert settings.search_max_limit == 50
    assert settings.finance_enabled is False
    assert settings.transaction_details_enabled is False
    assert settings.membership_fees_enabled is False
    assert settings.cemetery_enabled is False
    assert settings.cemetery_fees_enabled is False
    assert settings.statistics_enabled is False
    assert settings.individual_payment_status_enabled is False
    assert settings.unpaid_details_enabled is False
    assert settings.fiscal_year_start_month is None
    assert settings.membership_fee_category_ids == ()
    assert settings.cemetery_fee_category_ids == ()


def test_load_env_file_sets_missing_values_and_keeps_existing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "JIIN_WRITE_STORE_DIRECTORY='C:\\store path'\nJIIN_WRITE_MODE=production\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("JIIN_WRITE_STORE_DIRECTORY", raising=False)
    monkeypatch.setenv("JIIN_WRITE_MODE", "preview")
    loaded = load_env_file(env_file)
    assert loaded == env_file
    assert os.environ["JIIN_WRITE_STORE_DIRECTORY"] == "C:\\store path"
    assert os.environ["JIIN_WRITE_MODE"] == "preview"


def test_settings_from_env() -> None:
    settings = Settings.from_env(
        {
            "JIIN_MCP_HOST": "localhost",
            "JIIN_MCP_PORT": "9000",
            "JIIN_MCP_PATH": "/test",
            "JIIN_MCP_LOG_LEVEL": "debug",
        }
    )
    assert settings == Settings(host="localhost", port=9000, path="/test", log_level="DEBUG")
    assert settings.is_loopback


@pytest.mark.parametrize(
    "env",
    [
        {"JIIN_MCP_HOST": ""},
        {"JIIN_MCP_PORT": "abc"},
        {"JIIN_MCP_PORT": "70000"},
        {"JIIN_MCP_PATH": "mcp"},
        {"JIIN_MCP_LOG_LEVEL": "VERBOSE"},
    ],
)
def test_settings_invalid(env: dict[str, str]) -> None:
    with pytest.raises(ConfigError):
        Settings.from_env(env)


# --- MCPプロトコル経由のテスト ---


async def _exercise(client: Client) -> None:
    async with client:
        assert client.server_info is not None
        assert client.server_info.name == SERVER_NAME
        assert client.server_info.version == __version__

        tools = {tool.name: tool for tool in await client.list_tools()}
        assert {
            "ping",
            "get_server_info",
            "echo",
            "check_access_environment",
            "check_database_connection",
            "get_database_overview",
            "list_tables",
            "describe_table",
            "get_primary_keys",
            "get_indexes",
            "get_relationships",
            "get_table_count",
            "search_members",
            "get_member",
            "get_household",
            "list_household_members",
            "search_deceased",
            "get_deceased",
            "search_memorial_services",
            "get_memorial_schedule",
            "get_write_capabilities",
            "prepare_update_household",
        } <= set(tools)
        read_only_names = {
            "ping",
            "get_server_info",
            "echo",
            "check_access_environment",
            "check_database_connection",
            "get_database_overview",
            "list_tables",
            "describe_table",
            "get_primary_keys",
            "get_indexes",
            "get_relationships",
            "get_table_count",
            "search_members",
            "get_member",
            "get_household",
            "list_household_members",
            "search_deceased",
            "get_deceased",
            "search_memorial_services",
            "get_memorial_schedule",
            "get_write_capabilities",
            "get_change_request",
            "list_change_requests",
        }
        for tool in tools.values():
            assert tool.description
            assert tool.annotations is not None
            if tool.name in read_only_names:
                assert tool.annotations.read_only_hint
        message_schema = tools["echo"].input_schema["properties"]["message"]
        assert message_schema["maxLength"] == system.ECHO_MAX_LENGTH

        ping = await client.call_tool("ping")
        assert ping.structured_content == {"status": "ok", "message": "pong"}

        info = await client.call_tool("get_server_info")
        assert info.structured_content is not None
        assert info.structured_content["version"] == __version__

        echo = await client.call_tool("echo", {"message": JAPANESE})
        assert echo.data == JAPANESE

        too_long = await client.call_tool(
            "echo", {"message": "a" * (system.ECHO_MAX_LENGTH + 1)}, raise_on_error=False
        )
        assert too_long.is_error


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_in_process_mcp(mode: str) -> None:
    asyncio.run(_exercise(Client(create_server(), mode=mode)))


def test_logging_excludes_input(caplog: pytest.LogCaptureFixture) -> None:
    secret = "ログに出してはいけない入力"

    async def run() -> None:
        async with Client(create_server()) as client:
            await client.call_tool("echo", {"message": secret})
            await client.call_tool(
                "echo",
                {"message": secret * 100},
                raise_on_error=False,
            )

    with caplog.at_level(logging.INFO):
        asyncio.run(run())

    text = caplog.text
    assert "サーバー起動" in text
    assert "サーバー終了" in text
    assert "ツール呼び出し tool='echo'" in text
    assert "ツール成功 tool='echo'" in text
    assert "ツール失敗 tool='echo'" in text
    assert secret not in text


@pytest.fixture
def http_server() -> Iterator[str]:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    env = {
        **os.environ,
        "JIIN_MCP_HOST": "127.0.0.1",
        "JIIN_MCP_PORT": str(port),
        "JIIN_MCP_PATH": "/mcp",
        "JIIN_MCP_LOG_LEVEL": "INFO",
        "JIIN_DB_ENABLED": "false",
        "JIIN_DB_PATH": "",
        "JIIN_DB_ALLOW_COUNTS": "false",
        "PYTHONUTF8": "1",
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "jiin_mcp.server"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 30
        while True:
            assert process.poll() is None, "サーバーが起動前に終了しました"
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    break
            except OSError:
                assert time.monotonic() < deadline, "サーバーの起動がタイムアウトしました"
                time.sleep(0.2)
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_streamable_http(http_server: str) -> None:
    asyncio.run(_exercise(Client(http_server, timeout=10)))
