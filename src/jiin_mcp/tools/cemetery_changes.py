"""墓地情報の変更案作成ツール。Accessへは書き込まない。"""

from __future__ import annotations

from typing import Annotated, Any

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field

from jiin_mcp.services import change_request_service
from jiin_mcp.tools.common import load_settings, run_tool
from jiin_mcp.tools.write_common import write_ok

_PREPARE = ToolAnnotations(
    read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
)


def prepare_create_cemetery_plot(
    household_id: Annotated[str, Field(description="世帯ID。", max_length=20)],
    location_id: Annotated[int, Field(description="墓場所ID。")],
    location_aux: Annotated[str | None, Field(description="墓場所補助。", max_length=14)] = None,
    plot_name: Annotated[str | None, Field(description="墓地名称。", max_length=16)] = None,
    fee: Annotated[int | None, Field(description="管理費。整数。")] = None,
    height: Annotated[float | None, Field(description="墓縦。")] = None,
    width: Annotated[float | None, Field(description="墓横。")] = None,
    area: Annotated[float | None, Field(description="墓面積。")] = None,
) -> dict[str, Any]:
    """墓地情報の新規登録案を作成します。墓地IDと区画番号は別です。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.prepare_create_cemetery_plot(
                load_settings(),
                household_id=household_id,
                location_id=location_id,
                location_aux=location_aux,
                plot_name=plot_name,
                fee=fee,
                height=height,
                width=width,
                area=area,
            )
        )

    return run_tool(handler)


def prepare_update_cemetery_plot(
    cemetery_id: Annotated[str, Field(description="墓地ID。", max_length=20)],
    plot_name: Annotated[str | None, Field(description="墓地名称。省略時は変更しません。")] = None,
    location_aux: Annotated[str | None, Field(description="墓場所補助。")] = None,
    fee: Annotated[int | None, Field(description="管理費。過去の納付記録は変更しません。")] = None,
    height: Annotated[float | None, Field(description="墓縦。")] = None,
    width: Annotated[float | None, Field(description="墓横。")] = None,
    area: Annotated[float | None, Field(description="墓面積。")] = None,
    clear_fields: Annotated[list[str] | None, Field(description="明示的に空にする項目。")] = None,
) -> dict[str, Any]:
    """墓地情報の変更案を作成します。承継や返還は扱いません。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.prepare_update_cemetery_plot(
                load_settings(),
                cemetery_id,
                clear_fields=clear_fields,
                plot_name=plot_name,
                location_aux=location_aux,
                fee=fee,
                height=height,
                width=width,
                area=area,
            )
        )

    return run_tool(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(prepare_create_cemetery_plot, title="墓地登録案の作成", annotations=_PREPARE)
    mcp.tool(prepare_update_cemetery_plot, title="墓地変更案の作成", annotations=_PREPARE)
