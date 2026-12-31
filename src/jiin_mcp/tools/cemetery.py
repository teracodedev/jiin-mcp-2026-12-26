"""墓地・墓地管理費の読み取り専用MCPツール。"""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field

from jiin_mcp.services import cemetery_fee_service, cemetery_service
from jiin_mcp.tools.common import load_settings, ok, run_tool

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)


def search_cemetery_plots(
    cemetery_id: Annotated[str | None, Field(description="墓地ID。省略可。", max_length=20)] = None,
    household_id: Annotated[
        str | None, Field(description="世帯ID。省略可。", max_length=20)
    ] = None,
    location_id: Annotated[int | None, Field(description="墓場所ID。省略可。")] = None,
    location_name: Annotated[
        str | None, Field(description="墓場所名。省略可。", max_length=100)
    ] = None,
    plot_name: Annotated[
        str | None, Field(description="墓地名称。省略可。", max_length=100)
    ] = None,
    plot_number: Annotated[
        str | None,
        Field(description="区画番号。管理方法が未確認のため補助検索に使います。", max_length=50),
    ] = None,
    limit: Annotated[int | None, Field(description="取得件数。")] = None,
    cursor: Annotated[str | None, Field(description="続き取得用カーソル。", max_length=32)] = None,
) -> dict[str, Any]:
    """墓地情報を検索します。墓地備考は返しません。墓地IDと区画番号は別です。"""

    def handler() -> dict[str, Any]:
        return ok(
            cemetery_service.search_cemetery_plots(
                load_settings(),
                cemetery_id=cemetery_id,
                household_id=household_id,
                location_id=location_id,
                location_name=location_name,
                plot_name=plot_name,
                plot_number=plot_number,
                limit=limit,
                cursor=cursor,
            )
        )

    return run_tool(handler)


def get_cemetery_plot(
    cemetery_id: Annotated[str, Field(description="墓地ID。必須。", max_length=20)],
) -> dict[str, Any]:
    """指定した墓地の詳細を取得します。寸法や面積の単位が不明な場合は単位を決めつけません。"""

    def handler() -> dict[str, Any]:
        return ok(cemetery_service.get_cemetery_plot(load_settings(), cemetery_id))

    return run_tool(handler)


def get_cemetery_fee_status(
    fiscal_year: Annotated[int | None, Field(description="対象年度。省略可。")] = None,
    household_id: Annotated[
        str | None, Field(description="世帯ID。省略可。", max_length=20)
    ] = None,
    cemetery_id: Annotated[str | None, Field(description="墓地ID。省略可。", max_length=20)] = None,
    payment_status: Annotated[str | None, Field(description="納付状況。省略可。")] = None,
    as_of_date: Annotated[str | None, Field(description="判定基準日。省略可。")] = None,
    limit: Annotated[int | None, Field(description="取得件数。")] = None,
    cursor: Annotated[str | None, Field(description="続き取得用カーソル。", max_length=32)] = None,
) -> dict[str, Any]:
    """墓地管理費の納付状況を返します。区画への充当が不明な入金は世帯単位で扱います。"""

    def handler() -> dict[str, Any]:
        return ok(
            cemetery_fee_service.get_cemetery_fee_status(
                load_settings(),
                fiscal_year=fiscal_year,
                household_id=household_id,
                cemetery_id=cemetery_id,
                payment_status=payment_status,
                as_of_date=as_of_date,
                limit=limit,
                cursor=cursor,
            )
        )

    return run_tool(handler)


def get_cemetery_fee_summary(
    fiscal_year: Annotated[int | None, Field(description="対象年度。省略可。")] = None,
    year_from: Annotated[int | None, Field(description="開始年度。省略可。")] = None,
    year_to: Annotated[int | None, Field(description="終了年度。省略可。")] = None,
    location_id: Annotated[int | None, Field(description="墓場所ID。省略可。")] = None,
    group_by: Annotated[str | None, Field(description="集計単位。省略可。")] = None,
    basis: Annotated[str | None, Field(description="集計基準。省略可。")] = None,
    as_of_date: Annotated[str | None, Field(description="判定基準日。省略可。")] = None,
) -> dict[str, Any]:
    """墓地管理費を集計します。区画数と世帯数を区別し、現在額を過去年度へ遡って適用しません。"""

    def handler() -> dict[str, Any]:
        return ok(
            cemetery_fee_service.get_cemetery_fee_summary(
                load_settings(),
                fiscal_year=fiscal_year,
                year_from=year_from,
                year_to=year_to,
                location_id=location_id,
                group_by=group_by,
                basis=basis,
                as_of_date=as_of_date,
            )
        )

    return run_tool(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(search_cemetery_plots, title="墓地情報の検索", annotations=_READ_ONLY)
    mcp.tool(get_cemetery_plot, title="墓地詳細の取得", annotations=_READ_ONLY)
    mcp.tool(get_cemetery_fee_status, title="墓地管理費の納付状況", annotations=_READ_ONLY)
    mcp.tool(get_cemetery_fee_summary, title="墓地管理費の集計", annotations=_READ_ONLY)
