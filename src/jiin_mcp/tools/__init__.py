"""MCPツール群。"""

from fastmcp import FastMCP

from jiin_mcp.tools import database, system


def register_tools(mcp: FastMCP) -> None:
    """すべてのツールをサーバーに登録する。"""
    system.register(mcp)
    database.register(mcp)
