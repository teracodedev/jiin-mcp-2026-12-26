"""個人情報を含まない監査ログ。通常のサーバーログとは分離する。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.errors import app_error
from jiin_mcp.storage.paths import audit_directory
from jiin_mcp.utils.dates import now_in_timezone

FORBIDDEN_KEYS = frozenset(
    {
        "name",
        "address",
        "phone",
        "secular_name",
        "dharma_name",
        "death_date",
        "amount",
        "sql",
        "connection_string",
        "password",
        "token",
    }
)


class AuditStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.directory = audit_directory(settings)
        self.path = self.directory / "write-audit.jsonl"

    def ensure_writable(self) -> None:
        if not self.settings.audit_enabled:
            raise app_error("AUDIT_LOG_FAILED", "監査ログが無効のため書き込みできません。")
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8"):
                pass
        except OSError:
            raise app_error("AUDIT_LOG_FAILED") from None

    def append(self, event: dict[str, Any]) -> None:
        self.ensure_writable()
        safe = {
            key: value
            for key, value in event.items()
            if key not in FORBIDDEN_KEYS and not str(key).endswith("_value")
        }
        safe.setdefault(
            "recorded_at",
            now_in_timezone(self.settings.timezone).isoformat(timespec="seconds"),
        )
        try:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(safe, ensure_ascii=False) + "\n")
        except OSError:
            raise app_error("AUDIT_LOG_FAILED") from None


def audit_ready_status(settings: Settings) -> dict[str, object]:
    if not settings.audit_enabled:
        return {"ready": False, "enabled": False}
    try:
        AuditStore(settings).ensure_writable()
        return {"ready": True, "enabled": True}
    except Exception:
        return {"ready": False, "enabled": True}


def audit_log_path(settings: Settings) -> Path:
    return AuditStore(settings).path
