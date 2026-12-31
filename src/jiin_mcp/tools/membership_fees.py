"""護持会費の読み取り専用MCPツール。"""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field

from jiin_mcp.services import membership_fee_service
from jiin_mcp.tools.common import load_settings, ok, run_tool

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)


def get_membership_fee_status(
    household_id: Annotated[str, Field(description="世帯ID。必須。", max_length=20)],
    fiscal_year: Annotated[int | None, Field(description="対象年度。省略可。")] = None,
    as_of_date: Annotated[str | None, Field(description="判定基準日 YYYY-MM-DD。省略可。")] = None,
) -> dict[str, Any]:
    """指定世帯の護持会費の納付状況を返します。

    請求額や納付対象が確認できない場合、未納とは判定しません。
    """

    def handler() -> dict[str, Any]:
        return ok(
            membership_fee_service.get_membership_fee_status(
                load_settings(),
                household_id=household_id,
                fiscal_year=fiscal_year,
                as_of_date=as_of_date,
            )
        )

    return run_tool(handler)


def search_membership_fee_status(
    fiscal_year: Annotated[int, Field(description="対象年度。必須。")],
    payment_status: Annotated[str | None, Field(description="納付状況。省略可。")] = None,
    district_id: Annotated[int | None, Field(description="地区ID。省略可。")] = None,
    household_id: Annotated[
        str | None, Field(description="世帯ID。省略可。", max_length=20)
    ] = None,
    as_of_date: Annotated[str | None, Field(description="判定基準日。省略可。")] = None,
    limit: Annotated[int | None, Field(description="取得件数。")] = None,
    cursor: Annotated[str | None, Field(description="続き取得用カーソル。", max_length=32)] = None,
) -> dict[str, Any]:
    """条件に合う護持会費の納付状況を検索します。

    納付記録がない世帯と、未納が確定した世帯を区別します。未納の個別情報には専用権限が必要です。
    """

    def handler() -> dict[str, Any]:
        return ok(
            membership_fee_service.search_membership_fee_status(
                load_settings(),
                fiscal_year=fiscal_year,
                payment_status=payment_status,
                district_id=district_id,
                household_id=household_id,
                as_of_date=as_of_date,
                limit=limit,
                cursor=cursor,
            )
        )

    return run_tool(handler)


def get_membership_fee_summary(
    fiscal_year: Annotated[int | None, Field(description="対象年度。省略可。")] = None,
    year_from: Annotated[int | None, Field(description="開始年度。省略可。")] = None,
    year_to: Annotated[int | None, Field(description="終了年度。省略可。")] = None,
    group_by: Annotated[str | None, Field(description="集計単位。year など。")] = None,
    basis: Annotated[
        str | None, Field(description="transaction_date または payment_year。")
    ] = None,
    as_of_date: Annotated[str | None, Field(description="判定基準日。省略可。")] = None,
) -> dict[str, Any]:
    """護持会費の入金を集計します。分母が不明な場合は収納率を計算しません。"""

    def handler() -> dict[str, Any]:
        return ok(
            membership_fee_service.get_membership_fee_summary(
                load_settings(),
                fiscal_year=fiscal_year,
                year_from=year_from,
                year_to=year_to,
                group_by=group_by,
                basis=basis,
                as_of_date=as_of_date,
            )
        )

    return run_tool(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(get_membership_fee_status, title="護持会費の納付状況", annotations=_READ_ONLY)
    mcp.tool(search_membership_fee_status, title="護持会費納付状況の検索", annotations=_READ_ONLY)
    mcp.tool(get_membership_fee_summary, title="護持会費の集計", annotations=_READ_ONLY)
