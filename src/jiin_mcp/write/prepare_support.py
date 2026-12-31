"""変更案作成の共通処理。"""

from __future__ import annotations

from datetime import date
from typing import Any

from jiin_mcp.config import MAX_WRITE_PENDING_REQUESTS, Settings
from jiin_mcp.database.connection import require_database_settings
from jiin_mcp.errors import app_error
from jiin_mcp.repositories.common import load_era_starts
from jiin_mcp.storage.request_store import RequestStore, expiry_timestamp
from jiin_mcp.write.catalog import OPERATIONS, operation_enabled
from jiin_mcp.write.textcheck import validate_text


def require_prepare(settings: Settings, operation_type: str) -> None:
    if not settings.write_enabled or settings.write_mode == "disabled":
        raise app_error("WRITE_DISABLED")
    if settings.write_mode not in {"preview", "test", "production"}:
        raise app_error("WRITE_MODE_INVALID")
    if operation_type not in OPERATIONS:
        raise app_error("INVALID_INPUT")
    if not operation_enabled(settings, operation_type):
        raise app_error("OPERATION_DISABLED")
    if settings.write_mode == "test":
        if not settings.db_enabled or not settings.test_db_path:
            raise app_error("WRITE_MODE_INVALID", "検証用データベースが設定されていません。")
    else:
        require_database_settings(settings)
    store = RequestStore(settings)
    if store.count_pending() >= MAX_WRITE_PENDING_REQUESTS:
        raise app_error("RATE_LIMITED")


def parse_positive_id(value: str | int | None, field: str) -> int:
    if value is None or value == "":
        raise app_error("REQUIRED_FIELD_MISSING", f"{field}は必須です。")
    if isinstance(value, bool):
        raise app_error("INVALID_INPUT", f"{field}が不正です。")
    text = str(value).strip().upper()
    if text[:1] in {"H", "F"}:
        text = text[1:]
    try:
        number = int(text)
    except ValueError:
        raise app_error("INVALID_INPUT", f"{field}が不正です。") from None
    if number < 1:
        raise app_error("INVALID_INPUT", f"{field}が不正です。")
    return number


def collect_changes(
    provided: dict[str, Any],
    allowlist: dict[str, tuple[str, str, int]],
    clear_fields: list[str] | None,
) -> dict[str, Any]:
    changes: dict[str, Any] = {}
    for field, value in provided.items():
        if value is None:
            continue
        if field not in allowlist:
            raise app_error("INVALID_INPUT", "更新できない項目です。")
        _column, label, size = allowlist[field]
        if field in {"fee", "height", "width", "area", "age_at_death", "birth_date", "death_date"}:
            changes[field] = value
            continue
        changes[field] = validate_text(str(value), field_label=label, max_length=size)
    for field in clear_fields or []:
        if field not in allowlist:
            raise app_error("INVALID_INPUT", "クリアできない項目です。")
        if field in {"name", "secular_name"}:
            raise app_error("REQUIRED_FIELD_MISSING", "必須項目はクリアできません。")
        changes[field] = ""
    if not changes:
        raise app_error("INVALID_INPUT", "更新項目が指定されていません。")
    return changes


def change_list(
    before: dict[str, Any],
    changes: dict[str, Any],
    allowlist: dict[str, tuple[str, str, int]],
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for field, after in changes.items():
        label = allowlist.get(field, (field, field, 0))[1]
        items.append(
            {
                "field": field,
                "label": label,
                "before": before.get(field),
                "after": None if after == "" else after,
                "cleared": after == "",
            }
        )
    return items


def wareki_parts(settings: Settings, death: date) -> dict[str, int | None]:
    from jiin_mcp.database.write_connection import read_settings_for_write

    eras = load_era_starts(read_settings_for_write(settings))
    chosen_id = None
    chosen_start = None
    for era_id, start in sorted(eras.items(), key=lambda item: item[1]):
        if start <= death.year:
            chosen_id = era_id
            chosen_start = start
    if chosen_id is None or chosen_start is None:
        return {
            "era_id": None,
            "death_year_era": None,
            "death_month": death.month,
            "death_day": death.day,
        }
    return {
        "era_id": chosen_id,
        "death_year_era": death.year - chosen_start + 1,
        "death_month": death.month,
        "death_day": death.day,
    }


def save_request(
    settings: Settings,
    *,
    operation_type: str,
    target_type: str,
    target_id: str | None,
    requested_changes: dict[str, Any],
    original_snapshot: dict[str, Any],
    preview: dict[str, Any],
) -> dict[str, Any]:
    created_at, expires_at = expiry_timestamp(settings)
    environment = settings.write_mode if settings.write_mode != "disabled" else "preview"
    store = RequestStore(settings)
    record = store.insert(
        {
            "operation_type": operation_type,
            "target_type": target_type,
            "target_id": target_id,
            "database_environment": environment,
            "created_at": created_at,
            "expires_at": expires_at,
            "requested_changes": requested_changes,
            "original_snapshot": original_snapshot,
            "preview": preview,
        }
    )
    return public_preview(record)


def public_preview(record: dict[str, Any], *, include_details: bool = True) -> dict[str, Any]:
    preview = dict(record.get("preview") or {})
    payload = {
        "request_id": record["request_id"],
        "operation": record["operation_type"],
        "request_status": record["status"],
        "database_environment": record["database_environment"],
        "created_at": record["created_at"],
        "expires_at": record["expires_at"],
        "approval_required": True,
        "approval_mode": "local",
        "database_modified": False,
        "warnings": preview.get("warnings") or [],
        "target": preview.get("target") or {},
        "changes": preview.get("changes") or [],
    }
    if include_details:
        for key in (
            "payment",
            "duplicate_check",
            "duplicate_candidates",
            "memorial_impact",
            "notes",
        ):
            if key in preview:
                payload[key] = preview[key]
    if record.get("result_payload"):
        payload["result"] = record["result_payload"]
        payload["database_modified"] = record["status"] in {"committed", "verified"}
        payload["request_status"] = record["status"]
    return payload
