"""接続確認用のシステムツール。"""

import logging
from datetime import datetime
from typing import Annotated, Literal, TypedDict

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from mcp_types import ToolAnnotations
from pydantic import Field

from jiin_mcp import SERVER_NAME, __version__

ECHO_MAX_LENGTH = 1000

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)


class PingResult(TypedDict):
    status: Literal["ok"]
    message: Literal["pong"]


class ServerInfo(TypedDict):
    name: str
    version: str
    status: Literal["running"]
    current_time: str
    write_enabled: bool
    write_mode: str


def ping() -> PingResult:
    """Jiin MCP Serverとの接続を確認します。疎通確認を求められたときに使用してください。"""
    return {"status": "ok", "message": "pong"}


def get_server_info() -> ServerInfo:
    """Jiin MCP Serverの基本情報を取得します。

    サーバー名、バージョン、稼働状態、現在日時（タイムゾーン付き）を確認するときに使用してください。
    """
    write_enabled = False
    write_mode = "disabled"
    try:
        from jiin_mcp.config import Settings

        settings = Settings.from_env()
        write_enabled = settings.write_enabled
        write_mode = settings.write_mode
    except Exception:
        write_enabled = False
        write_mode = "disabled"
    return {
        "name": SERVER_NAME,
        "version": __version__,
        "status": "running",
        "current_time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "write_enabled": write_enabled,
        "write_mode": write_mode,
    }


def echo(
    message: Annotated[
        str,
        Field(
            description=f"MCPサーバーに送信する文字列（最大{ECHO_MAX_LENGTH}文字）。",
            max_length=ECHO_MAX_LENGTH,
        ),
    ],
) -> str:
    """受け取った文字列をそのまま返します。MCPサーバーに文字列を送信して受信を確認するときに使用してください。"""
    if len(message) > ECHO_MAX_LENGTH:
        raise ToolError(
            f"message は{ECHO_MAX_LENGTH}文字以内で指定してください。",
            log_level=logging.WARNING,
        )
    return message


def register(mcp: FastMCP) -> None:
    mcp.tool(ping, title="接続確認", annotations=_READ_ONLY)
    mcp.tool(get_server_info, title="サーバー情報取得", annotations=_READ_ONLY)
    mcp.tool(echo, title="文字列の送受信確認", annotations=_READ_ONLY)
