"""ローカル承認。MCP引数やAIの文字列だけでは承認しない。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.errors import app_error
from jiin_mcp.services.write_service import execute_approved_request
from jiin_mcp.storage.request_store import RequestStore
from jiin_mcp.utils.dates import now_in_timezone
from jiin_mcp.write.prepare_support import public_preview


def list_pending(settings: Settings) -> list[dict[str, Any]]:
    rows = RequestStore(settings).list(status="pending", operation_type=None, limit=50, cursor=None)
    return [
        {
            "request_id": row["request_id"],
            "operation": row["operation_type"],
            "status": row["status"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "environment": row["database_environment"],
        }
        for row in rows
    ]


def show_request(settings: Settings, request_id: str) -> dict[str, Any]:
    record = RequestStore(settings).get(request_id)
    preview = public_preview(record, include_details=True)
    preview["approval_prompt"] = (
        "承認する場合は request_id を入力してください。未入力や不一致では書き込みません。"
    )
    preview["backup_ready"] = bool(settings.backup_directory)
    preview["related_changes"] = record["preview"].get("duplicate_candidates") or []
    return preview


def approve_request(
    settings: Settings,
    request_id: str,
    confirmation: str | None,
    *,
    execute: bool = True,
) -> dict[str, Any]:
    if confirmation is None or confirmation.strip() != request_id:
        raise app_error("APPROVAL_REQUIRED", "明示的な確認入力がないため承認しません。")
    store = RequestStore(settings)
    record = store.get(request_id)
    if record["status"] == "expired":
        raise app_error("REQUEST_EXPIRED")
    if record["status"] != "pending":
        raise app_error("REQUEST_ALREADY_EXECUTED")
    approved = store.transition(
        request_id,
        "approved",
        extra={"approved_at": now_in_timezone(settings.timezone).isoformat(timespec="seconds")},
    )
    if not execute:
        return public_preview(approved)
    if settings.write_mode not in {"test", "production"} or not settings.write_enabled:
        return {
            "request_id": request_id,
            "request_status": "approved",
            "database_modified": False,
            "message": "承認しましたが、現在のモードではデータベースへ書き込みません。",
        }
    return execute_approved_request(settings, request_id)


def reject_request(settings: Settings, request_id: str) -> dict[str, Any]:
    store = RequestStore(settings)
    record = store.get(request_id)
    if record["status"] != "pending":
        raise app_error("REQUEST_ALREADY_EXECUTED")
    updated = store.transition(request_id, "rejected")
    return {
        "request_id": updated["request_id"],
        "request_status": updated["status"],
        "database_modified": False,
    }
