"""戸主・世帯の変更案作成ツール。Accessへは書き込まない。"""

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


def prepare_create_household(
    name: Annotated[str, Field(description="戸主氏名。", max_length=22)],
    name_kana: Annotated[str | None, Field(description="フリガナ。", max_length=50)] = None,
    postal_code: Annotated[str | None, Field(description="郵便番号。", max_length=8)] = None,
    address1: Annotated[str | None, Field(description="住所1。", max_length=40)] = None,
    address2: Annotated[str | None, Field(description="住所2。", max_length=40)] = None,
    address3: Annotated[str | None, Field(description="住所3。", max_length=40)] = None,
    phone: Annotated[str | None, Field(description="電話番号。", max_length=14)] = None,
    mobile: Annotated[str | None, Field(description="携帯電話番号。", max_length=14)] = None,
    ledger_class: Annotated[int | None, Field(description="台帳区分ID。")] = None,
    district_id: Annotated[int | None, Field(description="地区ID。")] = None,
    registered_on: Annotated[
        str | None, Field(description="新規登録日。YYYY-MM-DD。", max_length=10)
    ] = None,
) -> dict[str, Any]:
    """新しい戸主・世帯の登録案を作成します。データベースは変更しません。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.prepare_create_household(
                load_settings(),
                name=name,
                name_kana=name_kana,
                postal_code=postal_code,
                address1=address1,
                address2=address2,
                address3=address3,
                phone=phone,
                mobile=mobile,
                ledger_class=ledger_class,
                district_id=district_id,
                registered_on=registered_on,
            )
        )

    return run_tool(handler)


def prepare_update_household(
    household_id: Annotated[str, Field(description="世帯ID（台帳ID）。", max_length=20)],
    name: Annotated[
        str | None, Field(description="氏名。省略時は変更しません。", max_length=22)
    ] = None,
    name_kana: Annotated[
        str | None, Field(description="フリガナ。省略時は変更しません。", max_length=50)
    ] = None,
    postal_code: Annotated[
        str | None, Field(description="郵便番号。省略時は変更しません。", max_length=8)
    ] = None,
    address1: Annotated[
        str | None, Field(description="住所1。省略時は変更しません。", max_length=40)
    ] = None,
    address2: Annotated[
        str | None, Field(description="住所2。省略時は変更しません。", max_length=40)
    ] = None,
    address3: Annotated[
        str | None, Field(description="住所3。省略時は変更しません。", max_length=40)
    ] = None,
    phone: Annotated[
        str | None, Field(description="電話番号。省略時は変更しません。", max_length=14)
    ] = None,
    mobile: Annotated[
        str | None, Field(description="携帯電話番号。省略時は変更しません。", max_length=14)
    ] = None,
    clear_fields: Annotated[
        list[str] | None, Field(description="明示的に空にする項目名。必須項目は指定できません。")
    ] = None,
) -> dict[str, Any]:
    """既存世帯の変更案を作成します。未指定項目は変更しません。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.prepare_update_household(
                load_settings(),
                household_id,
                clear_fields=clear_fields,
                name=name,
                name_kana=name_kana,
                postal_code=postal_code,
                address1=address1,
                address2=address2,
                address3=address3,
                phone=phone,
                mobile=mobile,
            )
        )

    return run_tool(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(prepare_create_household, title="世帯登録案の作成", annotations=_PREPARE)
    mcp.tool(prepare_update_household, title="世帯変更案の作成", annotations=_PREPARE)
