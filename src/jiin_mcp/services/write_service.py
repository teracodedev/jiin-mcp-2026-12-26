"""承認済み変更要求の実行。MCPツールからは呼び出さない。"""

from __future__ import annotations

import contextlib
from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.backup import create_backup
from jiin_mcp.database.file_identity import resolve_mdb
from jiin_mcp.database.query import fetch_one
from jiin_mcp.database.schema_mapping import COLUMNS, HOUSEHOLD_TABLE
from jiin_mcp.database.transaction import commit, rollback
from jiin_mcp.database.write_connection import (
    assert_write_target_allowed,
    read_settings_for_write,
    write_connection,
)
from jiin_mcp.database.write_lock import exclusive_write_lock
from jiin_mcp.errors import AppError, app_error
from jiin_mcp.repositories import (
    cemetery_writer,
    deceased_writer,
    family_writer,
    household_writer,
    payment_writer,
    write_reader,
)
from jiin_mcp.services.audit_service import Timer, ensure_audit_ready, record_event
from jiin_mcp.services.conflict_service import detect_conflict
from jiin_mcp.storage.request_store import RequestStore
from jiin_mcp.utils.dates import now_in_timezone
from jiin_mcp.write.catalog import OPERATIONS
from jiin_mcp.write.textcheck import texts_equal


def execute_approved_request(settings: Settings, request_id: str) -> dict[str, Any]:
    timer = Timer()
    store = RequestStore(settings)
    record = store.get(request_id)
    spec = OPERATIONS.get(record["operation_type"])
    if spec is None:
        raise app_error("INVALID_INPUT")
    if record["status"] == "unknown":
        raise app_error("COMMIT_STATUS_UNKNOWN")
    if record["status"] in {"verified", "committed"}:
        raise app_error("REQUEST_ALREADY_EXECUTED")
    if record["status"] == "executing":
        return _recover_unknown(settings, store, record)
    if record["status"] == "expired":
        raise app_error("REQUEST_EXPIRED")
    if record["status"] == "cancelled":
        raise app_error("REQUEST_CANCELLED")
    if record["status"] == "rejected":
        raise app_error("APPROVAL_REJECTED")
    if record["status"] != "approved":
        raise app_error("APPROVAL_REQUIRED")
    if not spec.test_execute_supported:
        raise app_error("PREVIEW_ONLY")
    if settings.write_mode == "production" and not spec.production_allowed:
        raise app_error("PRODUCTION_WRITE_NOT_ALLOWED")
    assert_write_target_allowed(settings)
    ensure_audit_ready(settings)

    with exclusive_write_lock(settings, timeout=settings.db_timeout):
        record = store.get(request_id)
        if record["status"] != "approved":
            raise app_error("REQUEST_ALREADY_EXECUTED")
        _recheck_conflict(settings, record)
        target = resolve_mdb(str(assert_write_target_allowed(settings)))
        backup = create_backup(settings, target)
        store.transition(
            request_id,
            "executing",
            extra={"backup_reference": backup["backup_id"]},
        )
        affected = 0
        new_id = None
        committed = False
        try:
            with write_connection(settings) as connection:
                try:
                    affected, new_id = _apply(connection, settings, record)
                    _verify_in_transaction(connection, record, new_id)
                    commit(connection)
                    committed = True
                except Exception:
                    if not committed:
                        rollback(connection)
                    raise
        except AppError as exc:
            status = "rolled_back" if not committed else "unknown"
            store.transition(
                request_id,
                "unknown" if committed else "rolled_back",
                extra={"error_code": exc.error_code, "result_status": status},
            )
            _audit(settings, record, status, backup["backup_id"], exc.error_code, timer, affected)
            if committed:
                raise app_error("COMMIT_STATUS_UNKNOWN") from None
            raise
        except Exception:
            status = "unknown" if committed else "failed"
            with contextlib.suppress(Exception):
                store.transition(
                    request_id,
                    status if status != "failed" else "failed",
                    extra={"error_code": "TRANSACTION_FAILED", "result_status": status},
                )
            _audit(
                settings,
                record,
                status,
                backup["backup_id"],
                "TRANSACTION_FAILED",
                timer,
                affected,
            )
            if committed:
                raise app_error("COMMIT_STATUS_UNKNOWN") from None
            raise app_error("TRANSACTION_FAILED") from None

        store.transition(
            request_id,
            "committed",
            extra={
                "executed_at": now_in_timezone(settings.timezone).isoformat(timespec="seconds"),
                "result_status": "committed",
            },
        )
        try:
            _verify_after_commit(settings, record, new_id)
        except Exception:
            store.transition(
                request_id,
                "unknown",
                extra={"error_code": "COMMIT_STATUS_UNKNOWN", "result_status": "unknown"},
            )
            _audit(
                settings,
                record,
                "unknown",
                backup["backup_id"],
                "COMMIT_STATUS_UNKNOWN",
                timer,
                affected,
            )
            raise app_error("COMMIT_STATUS_UNKNOWN") from None
        result = {
            "request_id": request_id,
            "request_status": "verified",
            "operation": record["operation_type"],
            "database_modified": True,
            "affected_rows": affected,
            "backup_created": True,
            "transaction_committed": True,
            "verification_passed": True,
            "new_id": new_id,
        }
        try:
            store.transition(
                request_id,
                "verified",
                extra={"result_status": "verified", "result_payload": result},
            )
            _audit(settings, record, "verified", backup["backup_id"], None, timer, affected)
        except AppError:
            store.transition(
                request_id,
                "unknown",
                extra={"error_code": "AUDIT_LOG_FAILED", "result_status": "unknown"},
            )
            raise app_error("COMMIT_STATUS_UNKNOWN") from None
        return result


def _apply(connection: Any, settings: Settings, record: dict[str, Any]) -> tuple[int, int | None]:
    operation = record["operation_type"]
    changes = record["requested_changes"]
    snapshot = record["original_snapshot"]
    if operation == "create_household":
        new_id = household_writer.insert_household(connection, changes)
        return 1, new_id
    if operation == "update_household":
        affected = household_writer.update_household(
            connection, int(record["target_id"]), changes, snapshot
        )
        return affected, int(record["target_id"])
    if operation == "create_family_member":
        values = dict(changes)
        values["line_number"] = write_reader.next_line_number(
            settings, "UTB002_家族", int(changes["household_id"])
        )
        new_id = family_writer.insert_family_member(connection, values)
        return 1, new_id
    if operation == "update_family_member":
        affected = family_writer.update_family_member(
            connection, int(record["target_id"]), changes, snapshot
        )
        return affected, int(record["target_id"])
    if operation == "register_deceased":
        if changes.get("existing_member_id"):
            affected = deceased_writer.register_existing_member(
                connection, int(changes["existing_member_id"]), changes
            )
            return affected, int(changes["existing_member_id"])
        values = dict(changes)
        values["line_number"] = write_reader.next_line_number(
            settings, "UTB002_家族", int(changes["household_id"])
        )
        new_id = deceased_writer.insert_deceased(connection, values)
        return 1, new_id
    if operation == "update_deceased":
        affected = deceased_writer.update_deceased(
            connection, int(record["target_id"]), changes, snapshot
        )
        return affected, int(record["target_id"])
    if operation == "register_payment":
        values = dict(changes)
        values["line_number"] = write_reader.next_line_number(
            settings, "UTB005_入出金", int(changes["household_id"])
        )
        new_id = payment_writer.insert_payment(connection, values)
        return 1, new_id
    if operation == "correct_payment":
        payment_writer.reject_correction()
    if operation == "create_cemetery_plot":
        values = dict(changes)
        values["line_number"] = write_reader.next_line_number(
            settings, "UTB004_墓地", int(changes["household_id"])
        )
        new_id = cemetery_writer.insert_plot(connection, values)
        return 1, new_id
    if operation == "update_cemetery_plot":
        affected = cemetery_writer.update_plot(
            connection, int(record["target_id"]), changes, snapshot
        )
        return affected, int(record["target_id"])
    raise app_error("INVALID_INPUT")


def _recheck_conflict(settings: Settings, record: dict[str, Any]) -> None:
    operation = record["operation_type"]
    snapshot = record["original_snapshot"]
    target_id = record.get("target_id")
    if operation == "update_household":
        row = write_reader.get_household_row(settings, int(target_id))
        current = write_reader.household_snapshot(row) if row else None
        detect_conflict(snapshot, current)
    elif operation in {"update_family_member", "update_deceased", "register_deceased"}:
        family_id = snapshot.get("family_id") or target_id
        if family_id and operation != "register_deceased":
            row = write_reader.get_family_row(settings, int(family_id))
            address = write_reader.get_family_address_row(settings, int(family_id))
            current = write_reader.family_snapshot(row, address) if row else None
            detect_conflict(
                {key: snapshot.get(key) for key in snapshot if key != "address"},
                {key: current.get(key) for key in current if key != "address"} if current else None,
            )
        elif operation == "register_deceased" and snapshot.get("family_id"):
            row = write_reader.get_family_row(settings, int(snapshot["family_id"]))
            current = write_reader.family_snapshot(row, None) if row else None
            detect_conflict(snapshot, current)
    elif operation == "update_cemetery_plot":
        row = write_reader.get_cemetery_row(settings, int(target_id))
        if row is None:
            raise app_error("WRITE_CONFLICT")
        current = {
            "plot_name": row.get("墓地名称"),
            "location_aux": row.get("墓場所補助"),
            "fee": row.get("管理費"),
            "height": row.get("墓縦"),
            "width": row.get("墓横"),
            "area": row.get("墓面積"),
            "household_id": row.get("台帳ID"),
        }
        detect_conflict(snapshot, current)


def _verify_in_transaction(connection: Any, record: dict[str, Any], new_id: int | None) -> None:
    if record["operation_type"] == "update_household" and new_id is not None:
        row = household_writer.read_household(connection, new_id)
        if row is None:
            raise app_error("VERIFICATION_FAILED")
        for field, value in record["requested_changes"].items():
            column = {
                "name": "氏名",
                "name_kana": "ﾌﾘｶﾞﾅ",
                "postal_code": "〒",
                "address1": "住所1",
                "address2": "住所2",
                "address3": "住所3",
                "phone": "電話",
                "mobile": "携帯",
            }.get(field)
            if column and not texts_equal(row.get(column), None if value == "" else value):
                raise app_error("VERIFICATION_FAILED")


def _verify_after_commit(settings: Settings, record: dict[str, Any], new_id: int | None) -> None:
    read_settings = read_settings_for_write(settings)
    operation = record["operation_type"]
    if operation == "create_household" and new_id is not None:
        row = write_reader.get_household_row(settings, new_id)
        if row is None or not texts_equal(row.get("氏名"), record["requested_changes"]["name"]):
            raise app_error("VERIFICATION_FAILED")
    elif operation == "update_household":
        row = write_reader.get_household_row(settings, int(record["target_id"]))
        if row is None:
            raise app_error("VERIFICATION_FAILED")
    elif operation == "register_payment" and new_id is not None:
        row = write_reader.get_transaction_row(settings, new_id)
        if row is None:
            raise app_error("VERIFICATION_FAILED")
    elif (operation.startswith("create_") or operation.startswith("register_")) and new_id is None:
        raise app_error("VERIFICATION_FAILED")
    fetch_one(
        read_settings,
        f"SELECT {COLUMNS.household_id} FROM [{HOUSEHOLD_TABLE}] WHERE 1 = 0",
    )


def _recover_unknown(
    settings: Settings, store: RequestStore, record: dict[str, Any]
) -> dict[str, Any]:
    store.transition(
        record["request_id"],
        "unknown",
        extra={"error_code": "COMMIT_STATUS_UNKNOWN", "result_status": "unknown"},
    )
    raise app_error("COMMIT_STATUS_UNKNOWN")


def _audit(
    settings: Settings,
    record: dict[str, Any],
    result_status: str,
    backup_id: object,
    error_code: str | None,
    timer: Timer,
    affected: int,
) -> None:
    record_event(
        settings,
        {
            "request_id": record["request_id"],
            "operation_type": record["operation_type"],
            "environment": record["database_environment"],
            "approved_at": record.get("approved_at"),
            "result_status": result_status,
            "changed_fields": list((record.get("requested_changes") or {}).keys()),
            "affected_rows": affected,
            "backup_id": backup_id,
            "error_code": error_code,
            "elapsed_ms": timer.elapsed_ms(),
        },
    )
