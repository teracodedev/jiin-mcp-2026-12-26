"""統計分析の読み取り専用MCPツール。"""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field

from jiin_mcp.services import financial_statistics_service, statistics_service
from jiin_mcp.tools.common import load_settings, ok, run_tool

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)


def get_member_statistics(
    metric: Annotated[str, Field(description="統計項目。household_count など。", max_length=64)],
    year_from: Annotated[int | None, Field(description="開始年。省略可。")] = None,
    year_to: Annotated[int | None, Field(description="終了年。省略可。")] = None,
    group_by: Annotated[str | None, Field(description="集計単位。省略可。")] = None,
    as_of_date: Annotated[str | None, Field(description="基準日。省略可。")] = None,
) -> dict[str, Any]:
    """門徒・世帯の統計を返します。氏名や住所は含みません。"""

    def handler() -> dict[str, Any]:
        return ok(
            statistics_service.get_member_statistics(
                load_settings(),
                metric=metric,
                year_from=year_from,
                year_to=year_to,
                group_by=group_by,
                as_of_date=as_of_date,
            )
        )

    return run_tool(handler)


def get_deceased_statistics(
    metric: Annotated[str, Field(description="統計項目。deaths_by_year など。", max_length=64)],
    year_from: Annotated[int | None, Field(description="開始年。省略可。")] = None,
    year_to: Annotated[int | None, Field(description="終了年。省略可。")] = None,
    group_by: Annotated[str | None, Field(description="集計単位。省略可。")] = None,
    district_id: Annotated[int | None, Field(description="地区ID。省略可。")] = None,
) -> dict[str, Any]:
    """過去帳の統計を返します。享年不明を0歳としては扱いません。"""

    def handler() -> dict[str, Any]:
        return ok(
            statistics_service.get_deceased_statistics(
                load_settings(),
                metric=metric,
                year_from=year_from,
                year_to=year_to,
                group_by=group_by,
                district_id=district_id,
            )
        )

    return run_tool(handler)


def get_cemetery_statistics(
    metric: Annotated[str, Field(description="統計項目。plot_count など。", max_length=64)],
    location_id: Annotated[int | None, Field(description="墓場所ID。省略可。")] = None,
    group_by: Annotated[str | None, Field(description="集計単位。省略可。")] = None,
    as_of_date: Annotated[str | None, Field(description="基準日。省略可。")] = None,
) -> dict[str, Any]:
    """墓地の統計を返します。空き区画数や使用率は推測しません。"""

    def handler() -> dict[str, Any]:
        return ok(
            statistics_service.get_cemetery_statistics(
                load_settings(),
                metric=metric,
                location_id=location_id,
                group_by=group_by,
                as_of_date=as_of_date,
            )
        )

    return run_tool(handler)


def get_financial_statistics(
    year_from: Annotated[int, Field(description="開始年または開始年度。")],
    year_to: Annotated[int, Field(description="終了年または終了年度。")],
    period_type: Annotated[
        str | None, Field(description="calendar_year / fiscal_year / month。")
    ] = None,
    category_ids: Annotated[list[int] | None, Field(description="費目ID一覧。省略可。")] = None,
    transaction_type: Annotated[str | None, Field(description="income / expense / both。")] = None,
    group_by: Annotated[str | None, Field(description="year / month / category など。")] = None,
    basis: Annotated[
        str | None, Field(description="transaction_date または payment_year。")
    ] = None,
) -> dict[str, Any]:
    """入出金の統計を返します。寺院管理ソフト内の集計であり、宗教法人全体の決算ではありません。"""

    def handler() -> dict[str, Any]:
        return ok(
            financial_statistics_service.get_financial_statistics(
                load_settings(),
                year_from=year_from,
                year_to=year_to,
                period_type=period_type,
                category_ids=category_ids,
                transaction_type=transaction_type,
                group_by=group_by,
                basis=basis,
            )
        )

    return run_tool(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(get_member_statistics, title="門徒・世帯の統計", annotations=_READ_ONLY)
    mcp.tool(get_deceased_statistics, title="過去帳の統計", annotations=_READ_ONLY)
    mcp.tool(get_cemetery_statistics, title="墓地の統計", annotations=_READ_ONLY)
    mcp.tool(get_financial_statistics, title="入出金の統計", annotations=_READ_ONLY)
