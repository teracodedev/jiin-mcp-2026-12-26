"""変更要求管理のMCPツール。承認とAccess書き込みは行わない。"""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field

from jiin_mcp.services import change_request_service
from jiin_mcp.tools.common import load_settings, run_tool
from jiin_mcp.tools.write_common import write_ok

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)
_LOCAL_WRITE = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
)


def get_write_capabilities() -> dict[str, Any]:
    """現在利用できる登録・更新機能の状況を返します。

    実行モード、承認方式、バックアップと監査の準備状況、検証済み機能を確認するときに使います。
    フルパスや秘密情報は返しません。
    """

    def handler() -> dict[str, Any]:
        return write_ok(change_request_service.get_write_capabilities(load_settings()))

    return run_tool(handler)


def get_change_request(
    request_id: Annotated[str, Field(description="変更要求ID。", min_length=8, max_length=80)],
) -> dict[str, Any]:
    """変更要求の状態とプレビューを取得します。個人情報は既存の権限に従います。"""

    def handler() -> dict[str, Any]:
        return write_ok(change_request_service.get_change_request(load_settings(), request_id))

    return run_tool(handler)


def list_change_requests(
    status: Annotated[str | None, Field(description="状態。省略可。", max_length=32)] = None,
    operation_type: Annotated[
        str | None, Field(description="操作種別。省略可。", max_length=40)
    ] = None,
    limit: Annotated[int | None, Field(description="取得件数。最大50。")] = None,
    cursor: Annotated[str | None, Field(description="続き取得用カーソル。", max_length=40)] = None,
) -> dict[str, Any]:
    """変更要求の一覧を返します。一覧では個人情報を最小限にします。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.list_change_requests(
                load_settings(),
                status=status,
                operation_type=operation_type,
                limit=limit,
                cursor=cursor,
            )
        )

    return run_tool(handler)


def cancel_change_request(
    request_id: Annotated[
        str, Field(description="取消する変更要求ID。", min_length=8, max_length=80)
    ],
) -> dict[str, Any]:
    """承認待ちの変更要求を取り消します。実行済みの更新は取り消しません。"""

    def handler() -> dict[str, Any]:
        return write_ok(change_request_service.cancel_change_request(load_settings(), request_id))

    return run_tool(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(get_write_capabilities, title="書き込み機能の確認", annotations=_READ_ONLY)
    mcp.tool(get_change_request, title="変更要求の取得", annotations=_READ_ONLY)
    mcp.tool(list_change_requests, title="変更要求一覧", annotations=_READ_ONLY)
    mcp.tool(cancel_change_request, title="変更要求の取消", annotations=_LOCAL_WRITE)
