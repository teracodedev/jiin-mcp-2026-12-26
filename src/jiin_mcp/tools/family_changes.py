"""家族の変更案作成ツール。Accessへは書き込まない。"""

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


def prepare_create_family_member(
    household_id: Annotated[str, Field(description="世帯ID。", max_length=20)],
    name: Annotated[str, Field(description="氏名。", max_length=22)],
    name_kana: Annotated[str | None, Field(description="フリガナ。", max_length=50)] = None,
    relationship: Annotated[str | None, Field(description="続柄。", max_length=50)] = None,
    birth_date: Annotated[str | None, Field(description="生年月日。YYYY-MM-DD。")] = None,
    postal_code: Annotated[str | None, Field(description="個別郵便番号。", max_length=8)] = None,
    address1: Annotated[str | None, Field(description="個別住所1。", max_length=40)] = None,
    address2: Annotated[str | None, Field(description="個別住所2。", max_length=40)] = None,
    address3: Annotated[str | None, Field(description="個別住所3。", max_length=40)] = None,
    phone: Annotated[str | None, Field(description="個別電話番号。", max_length=14)] = None,
    mobile: Annotated[str | None, Field(description="個別携帯電話番号。", max_length=14)] = None,
) -> dict[str, Any]:
    """既存世帯へ家族を追加する変更案を作成します。データベースへはまだ書き込みません。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.prepare_create_family_member(
                load_settings(),
                household_id=household_id,
                name=name,
                name_kana=name_kana,
                relationship=relationship,
                birth_date=birth_date,
                postal_code=postal_code,
                address1=address1,
                address2=address2,
                address3=address3,
                phone=phone,
                mobile=mobile,
            )
        )

    return run_tool(handler)


def prepare_update_family_member(
    member_id: Annotated[str, Field(description="家族ID。F付きでも指定できます。", max_length=32)],
    name: Annotated[str | None, Field(description="氏名。省略時は変更しません。")] = None,
    name_kana: Annotated[str | None, Field(description="フリガナ。省略時は変更しません。")] = None,
    relationship: Annotated[str | None, Field(description="続柄。省略時は変更しません。")] = None,
    birth_date: Annotated[str | None, Field(description="生年月日。省略時は変更しません。")] = None,
    postal_code: Annotated[str | None, Field(description="個別郵便番号。")] = None,
    address1: Annotated[
        str | None, Field(description="個別住所1。戸主住所は変更しません。")
    ] = None,
    address2: Annotated[str | None, Field(description="個別住所2。")] = None,
    address3: Annotated[str | None, Field(description="個別住所3。")] = None,
    phone: Annotated[str | None, Field(description="個別電話番号。")] = None,
    mobile: Annotated[str | None, Field(description="個別携帯電話番号。")] = None,
    clear_fields: Annotated[list[str] | None, Field(description="明示的に空にする項目。")] = None,
) -> dict[str, Any]:
    """家族情報の変更案を作成します。生存者を故人へ変更しません。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.prepare_update_family_member(
                load_settings(),
                member_id,
                clear_fields=clear_fields,
                name=name,
                name_kana=name_kana,
                relationship=relationship,
                birth_date=birth_date,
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
    mcp.tool(prepare_create_family_member, title="家族登録案の作成", annotations=_PREPARE)
    mcp.tool(prepare_update_family_member, title="家族変更案の作成", annotations=_PREPARE)
