"""入金の変更案作成ツール。Accessへは書き込まない。"""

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


def prepare_register_payment(
    household_id: Annotated[str, Field(description="世帯ID。", max_length=20)],
    category_id: Annotated[int, Field(description="費目ID。")],
    payment_date: Annotated[str, Field(description="入金日。YYYY-MM-DD。")],
    amount: Annotated[int, Field(description="入金額。整数円。")],
    payment_year: Annotated[int, Field(description="納付対象年度。入金日の年とは限りません。")],
    cemetery_id: Annotated[str | None, Field(description="墓地ID。省略可。")] = None,
    payment_method: Annotated[str | None, Field(description="納付方法。省略可。")] = None,
) -> dict[str, Any]:
    """入金登録の変更案を作成します。金額は整数で扱います。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.prepare_register_payment(
                load_settings(),
                household_id=household_id,
                category_id=category_id,
                payment_date=payment_date,
                amount=amount,
                payment_year=payment_year,
                cemetery_id=cemetery_id,
                payment_method=payment_method,
            )
        )

    return run_tool(handler)


def prepare_correct_payment(
    transaction_id: Annotated[str, Field(description="入出金ID。", max_length=20)],
    reason: Annotated[str | None, Field(description="訂正理由。", max_length=100)] = None,
) -> dict[str, Any]:
    """入金訂正のプレビューを作成します。記録の上書きや削除は行いません。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.prepare_correct_payment(
                load_settings(),
                transaction_id=transaction_id,
                reason=reason,
            )
        )

    return run_tool(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(prepare_register_payment, title="入金登録案の作成", annotations=_PREPARE)
    mcp.tool(prepare_correct_payment, title="入金訂正案の作成", annotations=_PREPARE)
