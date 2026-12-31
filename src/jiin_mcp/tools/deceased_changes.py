"""過去帳の変更案作成ツール。Accessへは書き込まない。"""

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


def prepare_register_deceased(
    household_id: Annotated[str, Field(description="世帯ID。", max_length=20)],
    existing_member_id: Annotated[
        str | None, Field(description="既存家族を故人にする場合の家族ID。")
    ] = None,
    secular_name: Annotated[str | None, Field(description="俗名。", max_length=22)] = None,
    secular_name_kana: Annotated[str | None, Field(description="俗名のフリガナ。")] = None,
    dharma_name: Annotated[str | None, Field(description="法名。")] = None,
    dharma_name_kana: Annotated[str | None, Field(description="法名のフリガナ。")] = None,
    death_date: Annotated[str | None, Field(description="命日。YYYY-MM-DD。")] = None,
    age_at_death: Annotated[int | None, Field(description="享年。不明なら省略。")] = None,
    birth_date: Annotated[str | None, Field(description="生年月日。")] = None,
    relationship: Annotated[str | None, Field(description="続柄。")] = None,
) -> dict[str, Any]:
    """過去帳への登録案を作成します。享年は自動計算しません。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.prepare_register_deceased(
                load_settings(),
                household_id=household_id,
                existing_member_id=existing_member_id,
                secular_name=secular_name,
                secular_name_kana=secular_name_kana,
                dharma_name=dharma_name,
                dharma_name_kana=dharma_name_kana,
                death_date=death_date,
                age_at_death=age_at_death,
                birth_date=birth_date,
                relationship=relationship,
            )
        )

    return run_tool(handler)


def prepare_update_deceased(
    deceased_id: Annotated[str, Field(description="故人ID。", max_length=32)],
    secular_name: Annotated[str | None, Field(description="俗名。省略時は変更しません。")] = None,
    secular_name_kana: Annotated[str | None, Field(description="俗名のフリガナ。")] = None,
    dharma_name: Annotated[str | None, Field(description="法名。")] = None,
    dharma_name_kana: Annotated[str | None, Field(description="法名のフリガナ。")] = None,
    death_date: Annotated[
        str | None, Field(description="命日。変更時は年忌影響を表示します。")
    ] = None,
    age_at_death: Annotated[int | None, Field(description="享年。自動計算しません。")] = None,
    relationship: Annotated[str | None, Field(description="続柄。")] = None,
    clear_fields: Annotated[list[str] | None, Field(description="明示的に空にする項目。")] = None,
) -> dict[str, Any]:
    """過去帳情報の修正案を作成します。年忌予約は更新しません。"""

    def handler() -> dict[str, Any]:
        return write_ok(
            change_request_service.prepare_update_deceased(
                load_settings(),
                deceased_id,
                clear_fields=clear_fields,
                secular_name=secular_name,
                secular_name_kana=secular_name_kana,
                dharma_name=dharma_name,
                dharma_name_kana=dharma_name_kana,
                death_date=death_date,
                age_at_death=age_at_death,
                relationship=relationship,
            )
        )

    return run_tool(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(prepare_register_deceased, title="過去帳登録案の作成", annotations=_PREPARE)
    mcp.tool(prepare_update_deceased, title="過去帳修正案の作成", annotations=_PREPARE)
