"""変更要求のSQLite保存。寺院管理MDBにはテーブルを追加しない。"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta
from typing import Any
from uuid import uuid4

from jiin_mcp.config import Settings
from jiin_mcp.errors import app_error
from jiin_mcp.storage.crypto import protect_payload, unprotect_payload
from jiin_mcp.storage.paths import request_db_path
from jiin_mcp.utils.dates import now_in_timezone

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "pending": frozenset({"approved", "rejected", "cancelled", "expired"}),
    "approved": frozenset({"executing", "expired", "cancelled", "conflict"}),
    "executing": frozenset({"committed", "failed", "rolled_back", "unknown", "conflict"}),
    "committed": frozenset({"verified", "unknown"}),
    "verified": frozenset(),
    "rejected": frozenset(),
    "cancelled": frozenset(),
    "expired": frozenset(),
    "conflict": frozenset(),
    "failed": frozenset(),
    "rolled_back": frozenset(),
    "unknown": frozenset(),
}

TERMINAL_STATUSES = frozenset(
    {
        "verified",
        "rejected",
        "cancelled",
        "expired",
        "conflict",
        "failed",
        "rolled_back",
        "unknown",
    }
)


def new_request_id() -> str:
    return "req_" + uuid4().hex


def payload_digest(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class RequestStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.path = request_db_path(settings)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS change_requests (
                    request_id TEXT PRIMARY KEY,
                    operation_type TEXT NOT NULL,
                    target_type TEXT NOT NULL,
                    target_id TEXT,
                    database_environment TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    status TEXT NOT NULL,
                    requested_changes TEXT NOT NULL,
                    original_snapshot TEXT NOT NULL,
                    preview TEXT NOT NULL,
                    payload_hash TEXT NOT NULL,
                    approved_at TEXT,
                    executed_at TEXT,
                    result_status TEXT,
                    backup_reference TEXT,
                    error_code TEXT,
                    result_payload TEXT
                )
                """
            )

    def expire_due(self) -> None:
        now = now_in_timezone(self.settings.timezone).isoformat(timespec="seconds")
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT request_id, status FROM change_requests "
                "WHERE status IN ('pending', 'approved')"
            ).fetchall()
            for row in rows:
                current = self.get(row["request_id"], expire=False)
                if current["expires_at"] <= now and current["status"] in {"pending", "approved"}:
                    self._set_status(connection, row["request_id"], current["status"], "expired")

    def purge_expired_payloads(self) -> None:
        cutoff = now_in_timezone(self.settings.timezone) - timedelta(
            days=self.settings.write_request_retention_days
        )
        stamp = cutoff.isoformat(timespec="seconds")
        empty = protect_payload({"purged": True})
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE change_requests
                SET requested_changes = ?, original_snapshot = ?, preview = ?
                WHERE created_at < ? AND status IN (
                    'verified', 'rejected', 'cancelled', 'expired',
                    'conflict', 'failed', 'rolled_back'
                )
                """,
                (empty, empty, empty, stamp),
            )

    def count_pending(self) -> int:
        self.expire_due()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS n FROM change_requests WHERE status = 'pending'"
            ).fetchone()
            return int(row["n"]) if row else 0

    def insert(self, record: dict[str, Any]) -> dict[str, Any]:
        self.expire_due()
        self.purge_expired_payloads()
        request_id = record.get("request_id") or new_request_id()
        payload = {
            "requested_changes": record["requested_changes"],
            "original_snapshot": record["original_snapshot"],
            "preview": record["preview"],
        }
        digest = payload_digest(payload)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO change_requests (
                    request_id, operation_type, target_type, target_id, database_environment,
                    created_at, expires_at, status, requested_changes, original_snapshot, preview,
                    payload_hash, approved_at, executed_at, result_status, backup_reference,
                    error_code, result_payload
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, NULL, NULL)
                """,
                (
                    request_id,
                    record["operation_type"],
                    record["target_type"],
                    record.get("target_id"),
                    record["database_environment"],
                    record["created_at"],
                    record["expires_at"],
                    "pending",
                    protect_payload(record["requested_changes"]),
                    protect_payload(record["original_snapshot"]),
                    protect_payload(record["preview"]),
                    digest,
                ),
            )
        return self.get(request_id)

    def get(self, request_id: str, *, expire: bool = True) -> dict[str, Any]:
        if expire:
            self.expire_due()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM change_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
        if row is None:
            raise app_error("REQUEST_NOT_FOUND")
        return self._decode(row)

    def list(
        self,
        *,
        status: str | None,
        operation_type: str | None,
        limit: int,
        cursor: str | None,
    ) -> list[dict[str, Any]]:
        self.expire_due()
        clauses = ["1 = 1"]
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if operation_type:
            clauses.append("operation_type = ?")
            params.append(operation_type)
        if cursor:
            clauses.append("created_at < ?")
            params.append(cursor)
        sql = (
            "SELECT * FROM change_requests WHERE "
            + " AND ".join(clauses)
            + " ORDER BY created_at DESC LIMIT ?"
        )
        params.append(limit)
        with self._connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        return [self._decode(row) for row in rows]

    def transition(
        self,
        request_id: str,
        new_status: str,
        *,
        extra: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        current = self.get(request_id)
        allowed = ALLOWED_TRANSITIONS.get(current["status"], frozenset())
        if new_status not in allowed:
            if current["status"] in TERMINAL_STATUSES:
                if current["status"] == "expired":
                    raise app_error("REQUEST_EXPIRED")
                if current["status"] == "cancelled":
                    raise app_error("REQUEST_CANCELLED")
                if current["status"] in {"verified", "committed", "unknown"}:
                    raise app_error("REQUEST_ALREADY_EXECUTED")
            raise app_error("INVALID_INPUT", "変更要求の状態を更新できません。")
        extra = extra or {}
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            latest = connection.execute(
                "SELECT status, payload_hash FROM change_requests WHERE request_id = ?",
                (request_id,),
            ).fetchone()
            if latest is None:
                connection.execute("ROLLBACK")
                raise app_error("REQUEST_NOT_FOUND")
            if latest["status"] != current["status"]:
                connection.execute("ROLLBACK")
                raise app_error("WRITE_CONFLICT", "変更要求の状態が他の処理で更新されています。")
            if latest["payload_hash"] != current["payload_hash"]:
                connection.execute("ROLLBACK")
                raise app_error("WRITE_CONFLICT", "承認後に変更内容が改変されています。")
            assignments = ["status = ?"]
            values: list[Any] = [new_status]
            for column in (
                "approved_at",
                "executed_at",
                "result_status",
                "backup_reference",
                "error_code",
            ):
                if column in extra:
                    assignments.append(f"{column} = ?")
                    values.append(extra[column])
            if "result_payload" in extra:
                assignments.append("result_payload = ?")
                values.append(protect_payload(extra["result_payload"]))
            values.append(request_id)
            connection.execute(
                f"UPDATE change_requests SET {', '.join(assignments)} WHERE request_id = ?",
                values,
            )
            connection.execute("COMMIT")
        return self.get(request_id, expire=False)

    def _set_status(
        self,
        connection: sqlite3.Connection,
        request_id: str,
        current: str,
        new_status: str,
    ) -> None:
        if new_status not in ALLOWED_TRANSITIONS.get(current, frozenset()):
            return
        connection.execute(
            "UPDATE change_requests SET status = ? WHERE request_id = ? AND status = ?",
            (new_status, request_id, current),
        )

    def _decode(self, row: sqlite3.Row) -> dict[str, Any]:
        requested = unprotect_payload(row["requested_changes"])
        snapshot = unprotect_payload(row["original_snapshot"])
        preview = unprotect_payload(row["preview"])
        digest = payload_digest(
            {
                "requested_changes": requested,
                "original_snapshot": snapshot,
                "preview": preview,
            }
        )
        if digest != row["payload_hash"] and not requested.get("purged"):
            raise app_error("WRITE_CONFLICT", "変更要求の内容が改変されています。")
        result_payload = None
        if row["result_payload"]:
            result_payload = unprotect_payload(row["result_payload"])
        return {
            "request_id": row["request_id"],
            "operation_type": row["operation_type"],
            "target_type": row["target_type"],
            "target_id": row["target_id"],
            "database_environment": row["database_environment"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "status": row["status"],
            "requested_changes": requested,
            "original_snapshot": snapshot,
            "preview": preview,
            "payload_hash": row["payload_hash"],
            "approved_at": row["approved_at"],
            "executed_at": row["executed_at"],
            "result_status": row["result_status"],
            "backup_reference": row["backup_reference"],
            "error_code": row["error_code"],
            "result_payload": result_payload,
        }


def expiry_timestamp(settings: Settings) -> tuple[str, str]:
    now = now_in_timezone(settings.timezone)
    expires = now + timedelta(seconds=settings.write_request_ttl_seconds)
    return now.isoformat(timespec="seconds"), expires.isoformat(timespec="seconds")


def parse_iso(value: str) -> datetime:
    return datetime.fromisoformat(value)
