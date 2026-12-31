"""監査ログ記録。個人情報は残さない。"""

from __future__ import annotations

import time
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.storage.audit_store import AuditStore


def record_event(settings: Settings, event: dict[str, Any]) -> None:
    AuditStore(settings).append(event)


def ensure_audit_ready(settings: Settings) -> None:
    AuditStore(settings).ensure_writable()


class Timer:
    def __init__(self) -> None:
        self.started = time.perf_counter()

    def elapsed_ms(self) -> int:
        return int((time.perf_counter() - self.started) * 1000)
