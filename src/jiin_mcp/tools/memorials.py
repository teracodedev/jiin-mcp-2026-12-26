"""年忌法要の読み取り専用MCPツール。"""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field

from jiin_mcp.services import memorial_service
from jiin_mcp.tools.common import load_settings, ok, run_tool

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)


def search_memorial_services(
    target_year: Annotated[int, Field(description="対象年（西暦）。必須。")],
    target_month: Annotated[int | None, Field(description="対象月。省略可。")] = None,
    target_day: Annotated[int | None, Field(description="対象日。省略可。")] = None,
    memorial_year: Annotated[int | None, Field(description="回忌。一周忌は 1。省略可。")] = None,
    household_id: Annotated[
        str | None, Field(description="世帯ID。省略可。", max_length=20)
    ] = None,
    deceased_id: Annotated[str | None, Field(description="故人ID。省略可。", max_length=32)] = None,
    limit: Annotated[
        int | None, Field(description="取得件数。上限はサーバー設定に従います。")
    ] = None,
    offset: Annotated[
        int | None, Field(description="取得開始位置。0から始まります。", ge=0)
    ] = None,
    cursor: Annotated[
        str | None,
        Field(description="続きを取得するための位置。next_cursor を渡します。", max_length=64),
    ] = None,
    review_offset: Annotated[
        int | None,
        Field(description="要確認対象者の取得開始位置。省略時は 0。", ge=0),
    ] = None,
) -> dict[str, Any]:
    """指定年の年忌法要対象者を、過去帳の命日から計算して検索します。

    結果は年忌法要の対象者であり、法要予約や実施済みかどうかは示しません。
    memorial_date は命日から計算した基準日です。
    """

    def handler() -> dict[str, Any]:
        return ok(
            memorial_service.search_memorial_services(
                load_settings(),
                target_year=target_year,
                target_month=target_month,
                target_day=target_day,
                memorial_year=memorial_year,
                household_id=household_id,
                deceased_id=deceased_id,
                limit=limit,
                offset=offset,
                cursor=cursor,
                review_offset=review_offset,
            )
        )

    return run_tool(handler)


def get_memorial_schedule(
    deceased_id: Annotated[
        str, Field(description="故人ID。F+家族ID、または家族ID。", min_length=1, max_length=32)
    ],
    from_year: Annotated[int | None, Field(description="開始年（西暦）。省略可。")] = None,
    to_year: Annotated[int | None, Field(description="終了年（西暦）。省略可。")] = None,
) -> dict[str, Any]:
    """指定した故人の年忌法要一覧を命日から計算します。実際の法要実施記録ではありません。"""

    def handler() -> dict[str, Any]:
        return ok(
            memorial_service.get_memorial_schedule(
                load_settings(),
                deceased_id,
                from_year=from_year,
                to_year=to_year,
            )
        )

    return run_tool(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(search_memorial_services, title="年忌法要対象者の検索", annotations=_READ_ONLY)
    mcp.tool(get_memorial_schedule, title="年忌法要一覧の計算", annotations=_READ_ONLY)
