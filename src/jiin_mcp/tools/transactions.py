"""入出金の読み取り専用MCPツール。"""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field

from jiin_mcp.services import transaction_service
from jiin_mcp.tools.common import load_settings, ok, run_tool

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)


def list_transaction_categories(
    name_filter: Annotated[
        str | None, Field(description="費目名の部分一致。省略可。", max_length=100)
    ] = None,
    limit: Annotated[int | None, Field(description="取得件数。")] = None,
    offset: Annotated[int | None, Field(description="取得開始位置。", ge=0)] = None,
) -> dict[str, Any]:
    """入出金の費目マスターを取得します。説明欄は返しません。

    護持会費や墓地管理費として設定されているかは、サーバー側の費目ID設定に基づきます。
    """

    def handler() -> dict[str, Any]:
        return ok(
            transaction_service.list_transaction_categories(
                load_settings(), name_filter=name_filter, limit=limit, offset=offset
            )
        )

    return run_tool(handler)


def search_transactions(
    household_id: Annotated[
        str | None, Field(description="世帯ID。省略可。", max_length=20)
    ] = None,
    category_id: Annotated[int | None, Field(description="費目ID。省略可。")] = None,
    transaction_type: Annotated[str | None, Field(description="income / expense。省略可。")] = None,
    date_from: Annotated[str | None, Field(description="開始日 YYYY-MM-DD。省略可。")] = None,
    date_to: Annotated[str | None, Field(description="終了日 YYYY-MM-DD。省略可。")] = None,
    fiscal_year: Annotated[int | None, Field(description="会計年度。開始月の設定が必要。")] = None,
    payment_year: Annotated[
        int | None, Field(description="納付対象年度。現行DBでは未対応。")
    ] = None,
    limit: Annotated[int | None, Field(description="取得件数。")] = None,
    cursor: Annotated[str | None, Field(description="続き取得用カーソル。", max_length=32)] = None,
) -> dict[str, Any]:
    """期間や費目などを指定して入出金履歴を検索します。無条件の全件検索はできません。

    銀行口座や備考欄は返しません。納付義務や未納判定は行いません。
    """

    def handler() -> dict[str, Any]:
        return ok(
            transaction_service.search_transactions(
                load_settings(),
                household_id=household_id,
                category_id=category_id,
                transaction_type=transaction_type,
                date_from=date_from,
                date_to=date_to,
                fiscal_year=fiscal_year,
                payment_year=payment_year,
                limit=limit,
                cursor=cursor,
            )
        )

    return run_tool(handler)


def get_household_transactions(
    household_id: Annotated[str, Field(description="世帯ID。必須。", max_length=20)],
    category_id: Annotated[int | None, Field(description="費目ID。省略可。")] = None,
    date_from: Annotated[str | None, Field(description="開始日 YYYY-MM-DD。省略可。")] = None,
    date_to: Annotated[str | None, Field(description="終了日 YYYY-MM-DD。省略可。")] = None,
    fiscal_year: Annotated[int | None, Field(description="会計年度。省略可。")] = None,
    payment_year: Annotated[
        int | None, Field(description="納付対象年度。現行DBでは未対応。")
    ] = None,
    limit: Annotated[int | None, Field(description="取得件数。")] = None,
    cursor: Annotated[str | None, Field(description="続き取得用カーソル。", max_length=32)] = None,
) -> dict[str, Any]:
    """指定した世帯の入出金履歴を取得します。

    合計金額は条件に一致する全件の集計であり、表示中ページだけの合計ではありません。
    """

    def handler() -> dict[str, Any]:
        return ok(
            transaction_service.get_household_transactions(
                load_settings(),
                household_id=household_id,
                category_id=category_id,
                date_from=date_from,
                date_to=date_to,
                fiscal_year=fiscal_year,
                payment_year=payment_year,
                limit=limit,
                cursor=cursor,
            )
        )

    return run_tool(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(list_transaction_categories, title="入出金費目一覧", annotations=_READ_ONLY)
    mcp.tool(search_transactions, title="入出金履歴の検索", annotations=_READ_ONLY)
    mcp.tool(get_household_transactions, title="世帯の入出金履歴", annotations=_READ_ONLY)
