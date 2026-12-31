"""操作ごとの安全性分類。入金訂正はプレビューのみ。"""

from __future__ import annotations

from dataclasses import dataclass

from jiin_mcp.config import Settings


@dataclass(frozen=True)
class OperationSpec:
    operation_type: str
    flag_name: str
    preview_supported: bool
    test_execute_supported: bool
    production_allowed: bool
    verification: str
    notes: str


OPERATIONS: dict[str, OperationSpec] = {
    "create_household": OperationSpec(
        "create_household",
        "household_create_enabled",
        True,
        True,
        True,
        "implemented_test_mdb_and_production_enabled",
        "ｶﾅ行、住所履歴、関連テーブル更新は未確認です。",
    ),
    "update_household": OperationSpec(
        "update_household",
        "household_update_enabled",
        True,
        True,
        True,
        "implemented_test_mdb_and_production_enabled",
        "氏名変更時のｶﾅ行更新と住所履歴は未確認です。",
    ),
    "create_family_member": OperationSpec(
        "create_family_member",
        "family_create_enabled",
        True,
        True,
        True,
        "implemented_test_mdb_and_production_enabled",
        "行番号採番と関連登録は未確認です。",
    ),
    "update_family_member": OperationSpec(
        "update_family_member",
        "family_update_enabled",
        True,
        True,
        True,
        "implemented_test_mdb_and_production_enabled",
        "個別住所レコードの運用は検証用MDBでのみ確認します。",
    ),
    "register_deceased": OperationSpec(
        "register_deceased",
        "deceased_create_enabled",
        True,
        True,
        True,
        "implemented_test_mdb_and_production_enabled",
        "年忌案内や関連作業テーブルへの反映は未確認です。",
    ),
    "update_deceased": OperationSpec(
        "update_deceased",
        "deceased_update_enabled",
        True,
        True,
        True,
        "implemented_test_mdb_and_production_enabled",
        "命日変更時の年忌予約更新は行いません。",
    ),
    "register_payment": OperationSpec(
        "register_payment",
        "payment_create_enabled",
        True,
        True,
        True,
        "implemented_test_mdb_and_production_enabled",
        "納付対象年度カラムは存在しません。集計反映は未確認です。",
    ),
    "correct_payment": OperationSpec(
        "correct_payment",
        "payment_correction_enabled",
        True,
        False,
        False,
        "preview_only",
        "既存ソフトの訂正仕様が未確認のためプレビューのみです。",
    ),
    "create_cemetery_plot": OperationSpec(
        "create_cemetery_plot",
        "cemetery_create_enabled",
        True,
        True,
        True,
        "implemented_test_mdb_and_production_enabled",
        "区画番号と行番号の管理方法は未確認です。",
    ),
    "update_cemetery_plot": OperationSpec(
        "update_cemetery_plot",
        "cemetery_update_enabled",
        True,
        True,
        True,
        "implemented_test_mdb_and_production_enabled",
        "管理費変更が過去請求へ与える影響は未確認です。",
    ),
}


def operation_enabled(settings: Settings, operation_type: str) -> bool:
    spec = OPERATIONS[operation_type]
    if operation_type in {"create_family_member", "update_family_member"}:
        member_flag = (
            settings.member_create_enabled
            if operation_type == "create_family_member"
            else settings.member_update_enabled
        )
        return bool(getattr(settings, spec.flag_name) or member_flag)
    return bool(getattr(settings, spec.flag_name))


def capabilities(settings: Settings) -> dict[str, object]:
    available: list[dict[str, object]] = []
    verified: list[str] = []
    unverified: list[str] = []
    production: list[str] = []
    for spec in OPERATIONS.values():
        enabled = operation_enabled(settings, spec.operation_type)
        preview = settings.write_preview_available and enabled and spec.preview_supported
        execute = settings.write_execute_available and enabled and spec.test_execute_supported
        production_available = (
            settings.write_enabled
            and settings.write_mode == "production"
            and enabled
            and spec.production_allowed
            and spec.test_execute_supported
        )
        item = {
            "operation": spec.operation_type,
            "enabled": enabled,
            "preview_available": preview,
            "test_execute_available": execute and settings.write_mode == "test",
            "production_available": production_available,
            "verification": spec.verification,
            "notes": spec.notes,
        }
        available.append(item)
        if spec.verification.startswith("implemented"):
            verified.append(spec.operation_type)
        else:
            unverified.append(spec.operation_type)
        if spec.production_allowed:
            production.append(spec.operation_type)
    return {
        "operations": available,
        "verified_operations": verified,
        "unverified_operations": list(OPERATIONS),
        "production_operations": production,
    }
