"""MCPツール群。"""

from fastmcp import FastMCP

from jiin_mcp.tools import (
    cemetery,
    cemetery_changes,
    change_requests,
    database,
    deceased,
    deceased_changes,
    family_changes,
    household_changes,
    members,
    membership_fees,
    memorials,
    payment_changes,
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
    change_requests.register(mcp)
    household_changes.register(mcp)
    family_changes.register(mcp)
    deceased_changes.register(mcp)
    payment_changes.register(mcp)
    cemetery_changes.register(mcp)
