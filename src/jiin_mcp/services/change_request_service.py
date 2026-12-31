"""変更要求の作成・参照・取消。Accessへの書き込みは行わない。"""

from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.backup import backup_ready_status
from jiin_mcp.errors import app_error
from jiin_mcp.repositories import write_reader
from jiin_mcp.services.duplicate_service import (
    household_duplicate_candidates,
    payment_duplicate_candidates,
)
from jiin_mcp.services.memorial_calculator import schedule_for
from jiin_mcp.storage.audit_store import audit_ready_status
from jiin_mcp.storage.request_store import RequestStore
from jiin_mcp.utils.dates import parse_iso_date, today_in_timezone
from jiin_mcp.write.catalog import capabilities
from jiin_mcp.write.fields import (
    CEMETERY_UPDATE_FIELDS,
    DECEASED_UPDATE_FIELDS,
    FAMILY_ADDRESS_FIELDS,
    FAMILY_UPDATE_FIELDS,
    HOUSEHOLD_UPDATE_FIELDS,
)
from jiin_mcp.write.prepare_support import (
    change_list,
    collect_changes,
    parse_positive_id,
    public_preview,
    require_prepare,
    save_request,
    wareki_parts,
)
from jiin_mcp.write.textcheck import validate_text


def get_write_capabilities(settings: Settings) -> dict[str, Any]:
    caps = capabilities(settings)
    return {
        "write_enabled": settings.write_enabled,
        "write_mode": settings.write_mode,
        "approval_mode": settings.write_approval_mode,
        "backup": backup_ready_status(settings),
        "audit": audit_ready_status(settings),
        "operations": caps["operations"],
        "verified_operations": caps["verified_operations"],
        "unverified_operations": caps["unverified_operations"],
        "production_operations": caps["production_operations"]
        if settings.write_mode == "production"
        else [],
        "limitations": [
            "初期状態では書き込みは無効です。",
            "確定処理はローカル承認CLIでのみ実行します。",
            "productionモードでは JIIN_DB_PATH のデータベースへ書き込みます。",
            "入金訂正はプレビューのみです。",
            "MCPツールから実行モードや環境変数は変更できません。",
        ],
    }


def get_change_request(settings: Settings, request_id: str) -> dict[str, Any]:
    if not request_id or not str(request_id).startswith("req_"):
        raise app_error("REQUEST_NOT_FOUND")
    record = RequestStore(settings).get(str(request_id).strip())
    payload = public_preview(record, include_details=settings.allow_contact_details)
    if not settings.allow_contact_details:
        payload["changes"] = [
            item
            for item in payload.get("changes") or []
            if item.get("field")
            not in {
                "postal_code",
                "address1",
                "address2",
                "address3",
                "phone",
                "mobile",
            }
        ]
        payload["contact_redacted"] = True
    return payload


def list_change_requests(
    settings: Settings,
    *,
    status: str | None = None,
    operation_type: str | None = None,
    limit: int | None = None,
    cursor: str | None = None,
) -> dict[str, Any]:
    size = 10 if limit is None else limit
    if not isinstance(size, int) or isinstance(size, bool) or size < 1 or size > 50:
        raise app_error("INVALID_INPUT", "取得件数が不正です。")
    rows = RequestStore(settings).list(
        status=status,
        operation_type=operation_type,
        limit=size,
        cursor=cursor,
    )
    items = [
        {
            "request_id": row["request_id"],
            "operation": row["operation_type"],
            "request_status": row["status"],
            "target_type": row["target_type"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
        }
        for row in rows
    ]
    next_cursor = items[-1]["created_at"] if len(items) == size else None
    return {"items": items, "returned_count": len(items), "next_cursor": next_cursor}


def cancel_change_request(settings: Settings, request_id: str) -> dict[str, Any]:
    store = RequestStore(settings)
    record = store.get(request_id)
    if record["status"] != "pending":
        if record["status"] == "cancelled":
            raise app_error("REQUEST_CANCELLED")
        if record["status"] == "expired":
            raise app_error("REQUEST_EXPIRED")
        raise app_error("REQUEST_ALREADY_EXECUTED", "承認待ち以外の変更要求は取り消せません。")
    updated = store.transition(request_id, "cancelled")
    return {
        "request_id": updated["request_id"],
        "request_status": updated["status"],
        "database_modified": False,
    }


def prepare_create_household(settings: Settings, **fields: Any) -> dict[str, Any]:
    require_prepare(settings, "create_household")
    name = validate_text(fields.get("name"), field_label="氏名", max_length=22, required=True)
    values = {
        "name": name,
        "name_kana": validate_text(fields.get("name_kana"), field_label="フリガナ", max_length=50),
        "postal_code": validate_text(
            fields.get("postal_code"), field_label="郵便番号", max_length=8
        ),
        "address1": validate_text(fields.get("address1"), field_label="住所1", max_length=40),
        "address2": validate_text(fields.get("address2"), field_label="住所2", max_length=40),
        "address3": validate_text(fields.get("address3"), field_label="住所3", max_length=40),
        "phone": validate_text(fields.get("phone"), field_label="電話番号", max_length=14),
        "mobile": validate_text(fields.get("mobile"), field_label="携帯電話番号", max_length=14),
        "ledger_class": fields.get("ledger_class"),
        "district_id": fields.get("district_id"),
        "registered_on": fields.get("registered_on"),
    }
    if values["ledger_class"] is not None:
        ledger = parse_positive_id(values["ledger_class"], "ledger_class")
        if not write_reader.ledger_class_exists(settings, ledger):
            raise app_error("INVALID_MASTER_ID")
        values["ledger_class"] = ledger
    if values["district_id"] is not None:
        values["district_id"] = parse_positive_id(values["district_id"], "district_id")
    if values["registered_on"]:
        values["registered_on"] = parse_iso_date(str(values["registered_on"])).isoformat()
    duplicates = household_duplicate_candidates(
        settings, name=name, address1=values["address1"], phone=values["phone"]
    )
    warnings = [
        "同姓同名でも自動統合しません。",
        "ｶﾅ行、住所履歴、関連テーブルへの自動登録は未確認です。",
    ]
    preview = {
        "target": {"name": name},
        "changes": [
            {"field": key, "label": key, "before": None, "after": value}
            for key, value in values.items()
            if value not in (None, "")
        ],
        "duplicate_candidates": duplicates,
        "duplicate_check": "candidates_found" if duplicates else "no_candidate_found",
        "warnings": warnings,
    }
    return save_request(
        settings,
        operation_type="create_household",
        target_type="household",
        target_id=None,
        requested_changes=values,
        original_snapshot={},
        preview=preview,
    )


def prepare_update_household(
    settings: Settings,
    household_id: str | int,
    *,
    clear_fields: list[str] | None = None,
    **fields: Any,
) -> dict[str, Any]:
    require_prepare(settings, "update_household")
    hid = parse_positive_id(household_id, "household_id")
    row = write_reader.get_household_row(settings, hid)
    if row is None:
        raise app_error("INVALID_TARGET")
    snapshot = write_reader.household_snapshot(row)
    changes = collect_changes(fields, HOUSEHOLD_UPDATE_FIELDS, clear_fields)
    contact_fields = {"postal_code", "address1", "address2", "address3", "phone", "mobile"}
    if contact_fields.intersection(changes) and not settings.allow_contact_details:
        raise app_error("CONTACT_ACCESS_DENIED")
    warnings = []
    if "name" in changes or "name_kana" in changes:
        warnings.append("ｶﾅ行の更新方法は未確認のため、ｶﾅ行は変更しません。")
    if contact_fields.intersection(changes):
        warnings.append("住所履歴の保存方法は未確認のため、履歴カラムは更新しません。")
        warnings.append("戸主承継は通常更新の対象外です。")
    preview = {
        "target": {"household_id": str(hid), "name": snapshot.get("name")},
        "changes": change_list(snapshot, changes, HOUSEHOLD_UPDATE_FIELDS),
        "warnings": warnings,
    }
    return save_request(
        settings,
        operation_type="update_household",
        target_type="household",
        target_id=str(hid),
        requested_changes=changes,
        original_snapshot=snapshot,
        preview=preview,
    )


def prepare_create_family_member(settings: Settings, **fields: Any) -> dict[str, Any]:
    require_prepare(settings, "create_family_member")
    hid = parse_positive_id(fields.get("household_id"), "household_id")
    if write_reader.get_household_row(settings, hid) is None:
        raise app_error("INVALID_TARGET")
    name = validate_text(fields.get("name"), field_label="氏名", max_length=22, required=True)
    values: dict[str, Any] = {
        "household_id": hid,
        "name": name,
        "name_kana": validate_text(fields.get("name_kana"), field_label="フリガナ", max_length=50),
        "relationship": validate_text(
            fields.get("relationship"), field_label="続柄", max_length=50
        ),
        "birth_date": None,
        "address": {},
    }
    if fields.get("birth_date"):
        values["birth_date"] = parse_iso_date(str(fields["birth_date"])).isoformat()
    address = {}
    for key, (_column, label, size) in FAMILY_ADDRESS_FIELDS.items():
        if fields.get(key) is not None:
            address[key] = validate_text(fields.get(key), field_label=label, max_length=size)
    values["address"] = address
    preview_fields: list[tuple[str, str, Any]] = [
        ("name", "氏名", name),
        ("name_kana", "フリガナ", values["name_kana"]),
        ("relationship", "続柄", values["relationship"]),
        ("birth_date", "生年月日", values["birth_date"]),
    ]
    changes = [
        {"field": field, "label": label, "before": None, "after": value}
        for field, label, value in preview_fields
        if value not in (None, "")
    ]
    for key, (_column, label, _size) in FAMILY_ADDRESS_FIELDS.items():
        value = address.get(key)
        if value not in (None, ""):
            changes.append({"field": key, "label": label, "before": None, "after": value})
    preview = {
        "target": {"household_id": str(hid), "name": name},
        "changes": changes,
        "warnings": ["行番号の採番方法は未確認です。検証用データベースでは最大値+1を使います。"],
    }
    return save_request(
        settings,
        operation_type="create_family_member",
        target_type="family",
        target_id=str(hid),
        requested_changes=values,
        original_snapshot={"household_id": hid},
        preview=preview,
    )


def prepare_update_family_member(
    settings: Settings,
    member_id: str | int,
    *,
    clear_fields: list[str] | None = None,
    **fields: Any,
) -> dict[str, Any]:
    require_prepare(settings, "update_family_member")
    fid = parse_positive_id(member_id, "member_id")
    row = write_reader.get_family_row(settings, fid)
    if row is None:
        raise app_error("INVALID_TARGET")
    address = write_reader.get_family_address_row(settings, fid)
    snapshot = write_reader.family_snapshot(row, address)
    allowlist = {**FAMILY_UPDATE_FIELDS, **FAMILY_ADDRESS_FIELDS}
    changes = collect_changes(fields, allowlist, clear_fields)
    if FAMILY_ADDRESS_FIELDS.keys() & changes.keys() and not settings.allow_contact_details:
        raise app_error("CONTACT_ACCESS_DENIED")
    before = {
        **{key: snapshot.get(key) for key in FAMILY_UPDATE_FIELDS},
        **((snapshot.get("address") or {}) if snapshot.get("address") else {}),
    }
    warnings = ["個別住所の変更で戸主住所は変更しません。"]
    if address is None and FAMILY_ADDRESS_FIELDS.keys() & changes.keys():
        warnings.append("個別住所レコードが無いため、新規作成します。")
    preview = {
        "target": {"member_id": f"F{fid}", "name": snapshot.get("name")},
        "changes": change_list(before, changes, allowlist),
        "warnings": warnings,
    }
    return save_request(
        settings,
        operation_type="update_family_member",
        target_type="family",
        target_id=str(fid),
        requested_changes=changes,
        original_snapshot=snapshot,
        preview=preview,
    )


def prepare_register_deceased(settings: Settings, **fields: Any) -> dict[str, Any]:
    require_prepare(settings, "register_deceased")
    hid = parse_positive_id(fields.get("household_id"), "household_id")
    if write_reader.get_household_row(settings, hid) is None:
        raise app_error("INVALID_TARGET")
    existing_id = fields.get("existing_member_id")
    death_raw = fields.get("death_date")
    death = parse_iso_date(str(death_raw)) if death_raw else None
    if death and death > today_in_timezone(settings.timezone):
        raise app_error("INVALID_DATE", "未来の命日は登録できません。")
    birth = parse_iso_date(str(fields["birth_date"])) if fields.get("birth_date") else None
    if birth and death and birth > death:
        raise app_error("INVALID_DATE", "生年月日が命日より後です。")
    age = fields.get("age_at_death")
    if age is not None and (
        not isinstance(age, int) or isinstance(age, bool) or age < 0 or age > 150
    ):
        raise app_error("INVALID_INPUT", "享年が不正です。")
    values: dict[str, Any] = {
        "household_id": hid,
        "existing_member_id": None,
        "secular_name": validate_text(
            fields.get("secular_name"), field_label="俗名", max_length=22
        ),
        "secular_name_kana": validate_text(
            fields.get("secular_name_kana"), field_label="俗名のフリガナ", max_length=50
        ),
        "dharma_name": validate_text(fields.get("dharma_name"), field_label="法名", max_length=44),
        "dharma_name_kana": validate_text(
            fields.get("dharma_name_kana"), field_label="法名のフリガナ", max_length=60
        ),
        "death_date": death.isoformat() if death else None,
        "age_at_death": age,
        "birth_date": birth.isoformat() if birth else None,
        "relationship": validate_text(
            fields.get("relationship"), field_label="続柄", max_length=50
        ),
    }
    warnings = [
        "享年は指定値を使い、自動計算しません。",
        "関連する年忌案内テーブルは更新しません。",
    ]
    snapshot: dict[str, Any] = {"household_id": hid}
    if existing_id:
        fid = parse_positive_id(existing_id, "existing_member_id")
        row = write_reader.get_family_row(settings, fid)
        if row is None or int(row.get("台帳ID") or 0) != hid:
            raise app_error("INVALID_TARGET")
        snapshot = write_reader.family_snapshot(row, None)
        if int(snapshot.get("family_class") or 0) == 1:
            raise app_error("INVALID_TARGET", "既に過去帳へ登録されています。")
        values["existing_member_id"] = fid
        if not values["secular_name"]:
            values["secular_name"] = snapshot.get("name")
    elif not values["secular_name"]:
        raise app_error("REQUIRED_FIELD_MISSING", "俗名は必須です。")
    if death:
        values.update(wareki_parts(settings, death))
    members = write_reader.list_family_in_household(settings, hid)
    duplicates = [
        {"family_id": str(int(item["family_id"])), "reason": "same_name_in_household"}
        for item in members
        if values["secular_name"] and item.get("name") == values["secular_name"]
    ]
    preview = {
        "target": {
            "household_id": str(hid),
            "existing_member_id": values["existing_member_id"],
            "name": values["secular_name"],
        },
        "changes": [
            {"field": key, "label": key, "before": snapshot.get(key), "after": value}
            for key, value in values.items()
            if value not in (None, "") and key != "household_id"
        ],
        "duplicate_candidates": duplicates,
        "warnings": warnings,
    }
    return save_request(
        settings,
        operation_type="register_deceased",
        target_type="deceased",
        target_id=str(values["existing_member_id"] or hid),
        requested_changes=values,
        original_snapshot=snapshot,
        preview=preview,
    )


def prepare_update_deceased(
    settings: Settings,
    deceased_id: str | int,
    *,
    clear_fields: list[str] | None = None,
    **fields: Any,
) -> dict[str, Any]:
    require_prepare(settings, "update_deceased")
    fid = parse_positive_id(deceased_id, "deceased_id")
    row = write_reader.get_family_row(settings, fid)
    if row is None or int(row.get("家族区分") or 0) != 1:
        raise app_error("INVALID_TARGET")
    snapshot = write_reader.family_snapshot(row, None)
    changes = collect_changes(fields, DECEASED_UPDATE_FIELDS, clear_fields)
    if "age_at_death" in changes and changes["age_at_death"] != "":
        age = changes["age_at_death"]
        if not isinstance(age, int) or isinstance(age, bool) or age < 0 or age > 150:
            raise app_error("INVALID_INPUT", "享年が不正です。")
    memorial_impact = None
    warnings = ["既存の年忌法要予約や実施履歴は更新しません。"]
    if "death_date" in changes and changes["death_date"] != "":
        new_death = parse_iso_date(str(changes["death_date"]))
        if new_death > today_in_timezone(settings.timezone):
            raise app_error("INVALID_DATE", "未来の命日は登録できません。")
        changes["death_date"] = new_death.isoformat()
        changes.update(wareki_parts(settings, new_death))
        old_death = (
            date.fromisoformat(snapshot["death_date"]) if snapshot.get("death_date") else None
        )
        memorial_impact = {
            "before": [
                item.__dict__
                for item in schedule_for(
                    old_death,
                    old_death.year if old_death else None,
                    settings.memorial_years,
                    settings.memorial_leap_day,
                )
            ],
            "after": [
                item.__dict__
                for item in schedule_for(
                    new_death,
                    new_death.year,
                    settings.memorial_years,
                    settings.memorial_leap_day,
                )
            ],
        }
    preview = {
        "target": {"deceased_id": f"F{fid}", "name": snapshot.get("name")},
        "changes": change_list(snapshot, changes, DECEASED_UPDATE_FIELDS),
        "memorial_impact": memorial_impact,
        "warnings": warnings,
    }
    return save_request(
        settings,
        operation_type="update_deceased",
        target_type="deceased",
        target_id=str(fid),
        requested_changes=changes,
        original_snapshot=snapshot,
        preview=preview,
    )


def _parse_amount(value: object) -> int:
    if isinstance(value, bool) or value is None:
        raise app_error("INVALID_AMOUNT")
    if isinstance(value, float):
        raise app_error("INVALID_AMOUNT", "金額に浮動小数点は使用できません。")
    try:
        amount = Decimal(str(value))
    except InvalidOperation, ValueError:
        raise app_error("INVALID_AMOUNT") from None
    if amount != amount.to_integral_value() or amount <= 0:
        raise app_error("INVALID_AMOUNT")
    if amount > Decimal(100_000_000):
        raise app_error("INVALID_AMOUNT")
    return int(amount)


def prepare_register_payment(settings: Settings, **fields: Any) -> dict[str, Any]:
    require_prepare(settings, "register_payment")
    hid = parse_positive_id(fields.get("household_id"), "household_id")
    if write_reader.get_household_row(settings, hid) is None:
        raise app_error("INVALID_TARGET")
    if fields.get("category_id") is None:
        raise app_error("REQUIRED_FIELD_MISSING", "費目IDは必須です。")
    category_id = parse_positive_id(fields.get("category_id"), "category_id")
    if not write_reader.category_exists(settings, category_id):
        raise app_error("INVALID_MASTER_ID")
    if not fields.get("payment_date"):
        raise app_error("REQUIRED_FIELD_MISSING", "入金日は必須です。")
    payment_date = parse_iso_date(str(fields["payment_date"]))
    if fields.get("payment_year") is None:
        raise app_error("REQUIRED_FIELD_MISSING", "納付対象年度は必須です。")
    payment_year = fields.get("payment_year")
    if not isinstance(payment_year, int) or isinstance(payment_year, bool):
        raise app_error("INVALID_PAYMENT_YEAR")
    if payment_year < 1900 or payment_year > 2100:
        raise app_error("INVALID_PAYMENT_YEAR")
    amount = _parse_amount(fields.get("amount"))
    cemetery_id = fields.get("cemetery_id")
    if cemetery_id is not None:
        cid = parse_positive_id(cemetery_id, "cemetery_id")
        if write_reader.get_cemetery_row(settings, cid) is None:
            raise app_error("INVALID_TARGET")
    duplicates = payment_duplicate_candidates(
        settings,
        household_id=hid,
        category_id=category_id,
        payment_date=payment_date.isoformat(),
        amount=amount,
    )
    warnings = [
        "納付対象年度を保存するカラムは確認できていないため、変更要求にのみ保持します。",
        "同日同額の入金は別人・別件の可能性があるため、自動では同一判定しません。",
        "金銭情報の確定はローカル承認が必要です。",
    ]
    preview = {
        "target": {"household_id": str(hid)},
        "payment": {
            "household_id": str(hid),
            "category_id": category_id,
            "payment_date": payment_date.isoformat(),
            "payment_year": payment_year,
            "amount": amount,
            "currency": "JPY",
        },
        "duplicate_check": "candidates_found" if duplicates else "no_candidate_found",
        "duplicate_candidates": duplicates,
        "warnings": warnings,
        "changes": [
            {"field": "amount", "label": "入金額", "before": None, "after": amount},
        ],
    }
    return save_request(
        settings,
        operation_type="register_payment",
        target_type="payment",
        target_id=str(hid),
        requested_changes={
            "household_id": hid,
            "category_id": category_id,
            "payment_date": payment_date.isoformat(),
            "payment_year": payment_year,
            "amount": amount,
            "cemetery_id": cemetery_id,
            "payment_method": fields.get("payment_method"),
        },
        original_snapshot={"household_id": hid},
        preview=preview,
    )


def prepare_correct_payment(settings: Settings, **fields: Any) -> dict[str, Any]:
    require_prepare(settings, "correct_payment")
    tid = parse_positive_id(fields.get("transaction_id"), "transaction_id")
    row = write_reader.get_transaction_row(settings, tid)
    if row is None:
        raise app_error("INVALID_TARGET")
    preview = {
        "target": {"transaction_id": str(tid)},
        "changes": [
            {
                "field": "correction",
                "label": "訂正内容",
                "before": "既存記録を保持",
                "after": fields.get("reason") or "訂正案",
            }
        ],
        "warnings": [
            "入金訂正はプレビューのみです。",
            "物理削除、独自のマイナス入金、取消レコードの作成は行いません。",
            "実際の返金や銀行操作は行いません。",
        ],
        "execution_supported": False,
    }
    return save_request(
        settings,
        operation_type="correct_payment",
        target_type="payment",
        target_id=str(tid),
        requested_changes={"transaction_id": tid, "reason": fields.get("reason")},
        original_snapshot={"transaction_id": tid},
        preview=preview,
    )


def prepare_create_cemetery_plot(settings: Settings, **fields: Any) -> dict[str, Any]:
    require_prepare(settings, "create_cemetery_plot")
    hid = parse_positive_id(fields.get("household_id"), "household_id")
    if write_reader.get_household_row(settings, hid) is None:
        raise app_error("INVALID_TARGET")
    location_id = parse_positive_id(fields.get("location_id"), "location_id")
    if not write_reader.cemetery_location_exists(settings, location_id):
        raise app_error("INVALID_MASTER_ID")
    values = {
        "household_id": hid,
        "location_id": location_id,
        "location_aux": validate_text(
            fields.get("location_aux"), field_label="墓場所補助", max_length=14
        ),
        "plot_name": validate_text(fields.get("plot_name"), field_label="墓地名称", max_length=16),
        "fee": fields.get("fee"),
        "height": fields.get("height"),
        "width": fields.get("width"),
        "area": fields.get("area"),
    }
    if values["fee"] is not None:
        values["fee"] = _parse_amount(values["fee"]) if values["fee"] != 0 else 0
        if isinstance(fields.get("fee"), float):
            raise app_error("INVALID_AMOUNT")
    preview = {
        "target": {"household_id": str(hid)},
        "changes": [
            {"field": key, "label": key, "before": None, "after": value}
            for key, value in values.items()
            if value is not None
        ],
        "warnings": [
            "墓地IDと区画番号は別です。",
            "行番号の採番方法は未確認です。",
            "管理費の単位は未確認です。",
        ],
    }
    return save_request(
        settings,
        operation_type="create_cemetery_plot",
        target_type="cemetery",
        target_id=str(hid),
        requested_changes=values,
        original_snapshot={"household_id": hid},
        preview=preview,
    )


def prepare_update_cemetery_plot(
    settings: Settings,
    cemetery_id: str | int,
    *,
    clear_fields: list[str] | None = None,
    **fields: Any,
) -> dict[str, Any]:
    require_prepare(settings, "update_cemetery_plot")
    cid = parse_positive_id(cemetery_id, "cemetery_id")
    row = write_reader.get_cemetery_row(settings, cid)
    if row is None:
        raise app_error("INVALID_TARGET")
    snapshot = {
        "plot_name": row.get("墓地名称"),
        "location_aux": row.get("墓場所補助"),
        "fee": row.get("管理費"),
        "height": row.get("墓縦"),
        "width": row.get("墓横"),
        "area": row.get("墓面積"),
        "household_id": row.get("台帳ID"),
    }
    changes = collect_changes(fields, CEMETERY_UPDATE_FIELDS, clear_fields)
    if "fee" in changes and changes["fee"] != "":
        if isinstance(changes["fee"], float):
            raise app_error("INVALID_AMOUNT")
        changes["fee"] = int(changes["fee"])
        if changes["fee"] < 0:
            raise app_error("INVALID_AMOUNT")
    preview = {
        "target": {"cemetery_id": str(cid)},
        "changes": change_list(snapshot, changes, CEMETERY_UPDATE_FIELDS),
        "warnings": [
            "過去の納付記録は現在の管理費で上書きしません。",
            "使用者承継、返還、改葬は対象外です。",
        ],
    }
    return save_request(
        settings,
        operation_type="update_cemetery_plot",
        target_type="cemetery",
        target_id=str(cid),
        requested_changes=changes,
        original_snapshot=snapshot,
        preview=preview,
    )
