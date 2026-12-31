"""バックアップと監査ログのテスト。本番ファイルは使わない。"""

from __future__ import annotations

from pathlib import Path

import pytest
from write_support import skip_without_access, write_settings

from jiin_mcp.database.backup import create_backup, restore_backup_for_test
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.errors import AppError
from jiin_mcp.services.audit_service import record_event
from jiin_mcp.storage.audit_store import AuditStore


def test_backup_requires_directory(tmp_path: Path) -> None:
    skip_without_access()
    settings = write_settings(tmp_path, backup_directory="")
    with pytest.raises(AppError) as exc:
        create_backup(settings, Path(settings.test_db_path))
    assert exc.value.error_code == "BACKUP_REQUIRED"


def test_backup_restore_roundtrip(tmp_path: Path) -> None:
    skip_without_access()
    settings = write_settings(tmp_path)
    source = Path(settings.test_db_path)
    backup = create_backup(settings, source)
    backup_path = Path(settings.backup_directory) / f"{backup['backup_id']}.mdb"
    restored = tmp_path / "restored.mdb"
    restore_backup_for_test(backup_path, restored)
    assert restored.stat().st_size == source.stat().st_size
    second = create_backup(settings, source)
    assert second["backup_id"] != backup["backup_id"]


def test_audit_log_excludes_personal_data(tmp_path: Path) -> None:
    from jiin_mcp.config import Settings

    configured = Settings(
        audit_enabled=True,
        audit_directory=str(tmp_path / "audit"),
        write_store_directory=str(tmp_path / "store"),
        timezone="Asia/Tokyo",
    )
    record_event(
        configured,
        {
            "request_id": "req_test",
            "operation_type": "update_household",
            "name": "山田太郎",
            "amount": 10000,
            "changed_fields": ["phone"],
            "result_status": "verified",
        },
    )
    text = AuditStore(configured).path.read_text(encoding="utf-8")
    assert "山田太郎" not in text
    assert "10000" not in text
    assert "update_household" in text


def test_incomplete_backup_source_rejected(tmp_path: Path) -> None:
    from jiin_mcp.config import Settings

    source = tmp_path / "tiny.mdb"
    source.write_bytes(b"short")
    settings = Settings(
        backup_enabled=True,
        backup_directory=str(tmp_path / "backup"),
        timezone="Asia/Tokyo",
    )
    (tmp_path / "backup").mkdir()
    with pytest.raises((AppError, DatabaseError)):
        create_backup(settings, source)
