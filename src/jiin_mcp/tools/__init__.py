"""MCPツール群。"""

from fastmcp import FastMCP

from jiin_mcp.tools import (
    cemetery,
    database,
    deceased,
    members,
    membership_fees,
    memorials,
    statistics,
    system,
    transactions,
)


def register_tools(mcp: FastMCP) -> None:
    """すべてのツールをサーバーに登録する。"""
    system.register(mcp)
    database.register(mcp)
    members.register(mcp)
    deceased.register(mcp)
    memorials.register(mcp)
    transactions.register(mcp)
    membership_fees.register(mcp)
    cemetery.register(mcp)
    statistics.register(mcp)
