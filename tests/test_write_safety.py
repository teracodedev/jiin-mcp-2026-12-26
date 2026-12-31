"""書き込み無効化、承認、競合、金額、状態遷移の安全性テスト。"""

from __future__ import annotations

from pathlib import Path

import pytest
from conftest import write_jet_mdb

from jiin_mcp.cli.approve import main as approve_main
from jiin_mcp.config import ConfigError, Settings
from jiin_mcp.database.connection import build_connection_string, readonly_connection
from jiin_mcp.database.exceptions import DatabaseError
from jiin_mcp.database.file_identity import same_file
from jiin_mcp.database.transaction import ensure_dml
from jiin_mcp.database.write_connection import (
    assert_write_target_allowed,
    build_write_connection_string,
)
from jiin_mcp.errors import AppError
from jiin_mcp.services import approval_service, change_request_service
from jiin_mcp.services.conflict_service import detect_conflict
from jiin_mcp.storage.request_store import RequestStore
from jiin_mcp.tools import change_requests, household_changes
from jiin_mcp.write.textcheck import validate_text


def test_write_defaults_are_disabled() -> None:
    settings = Settings.from_env({})
    assert settings.write_enabled is False
    assert settings.write_mode == "disabled"
    assert settings.household_update_enabled is False
    assert settings.write_max_concurrency == 1


def test_invalid_write_mode_is_rejected() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"JIIN_WRITE_MODE": "admin"})


def test_readonly_connection_string_unchanged() -> None:
    conn = build_connection_string("Microsoft Access Driver (*.mdb)", r"C:\data\sample.mdb")
    assert "READONLY=1" in conn
    write = build_write_connection_string("Microsoft Access Driver (*.mdb)", r"C:\data\sample.mdb")
    assert "READONLY=0" in write
    assert "READONLY=1" not in write


def test_readonly_connection_has_no_write_flag() -> None:
    assert "write" not in readonly_connection.__code__.co_varnames


def test_prepare_rejected_when_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("JIIN_WRITE_ENABLED", "false")
    monkeypatch.setenv("JIIN_WRITE_MODE", "disabled")
    result = household_changes.prepare_update_household("1", phone="0311112222")
    assert result["status"] == "error"
    assert result["error_code"] == "WRITE_DISABLED"
    assert "登録しました" not in str(result)


def test_capabilities_hide_paths(tmp_path: Path) -> None:
    settings = Settings(
        write_enabled=False,
        write_mode="disabled",
        backup_directory=str(tmp_path / "secret-backup"),
        write_store_directory=str(tmp_path / "store"),
        audit_directory=str(tmp_path / "audit"),
    )
    data = change_request_service.get_write_capabilities(settings)
    dumped = str(data)
    assert "secret-backup" not in dumped
    assert data["write_mode"] == "disabled"
    assert data["production_operations"] == []


def test_preview_mode_cannot_execute(tmp_path: Path) -> None:
    settings = Settings(
        write_enabled=True,
        write_mode="preview",
        db_enabled=True,
        db_path=str(write_jet_mdb(tmp_path / "preview.mdb")),
        write_store_directory=str(tmp_path / "store"),
        household_update_enabled=True,
        allow_contact_details=True,
    )
    with pytest.raises(AppError) as exc:
        assert_write_target_allowed(settings)
    assert exc.value.error_code == "WRITE_DISABLED"


def test_production_mode_targets_primary_database(tmp_path: Path) -> None:
    path = write_jet_mdb(tmp_path / "prod.mdb")
    settings = Settings(
        write_enabled=True,
        write_mode="production",
        db_enabled=True,
        db_path=str(path),
        household_update_enabled=True,
    )
    target = assert_write_target_allowed(settings)
    assert target.resolve() == path.resolve()


def test_production_mode_without_path_is_rejected() -> None:
    settings = Settings(
        write_enabled=True,
        write_mode="production",
        db_enabled=True,
        db_path="",
        household_update_enabled=True,
    )
    with pytest.raises((AppError, DatabaseError)):
        assert_write_target_allowed(settings)


def test_test_mode_rejects_same_file(tmp_path: Path) -> None:
    path = write_jet_mdb(tmp_path / "same.mdb")
    settings = Settings(
        write_enabled=True,
        write_mode="test",
        db_enabled=True,
        db_path=str(path),
        test_db_path=str(path),
    )
    with pytest.raises((AppError, DatabaseError)):
        assert_write_target_allowed(settings)


def test_same_file_detects_hardlink(tmp_path: Path) -> None:
    original = write_jet_mdb(tmp_path / "a.mdb")
    linked = tmp_path / "b.mdb"
    try:
        linked.hardlink_to(original)
    except OSError:
        pytest.skip("ハードリンクを作成できません。")
    assert same_file(original, linked)


def test_dml_guard_rejects_delete_and_ddl() -> None:
    with pytest.raises(DatabaseError):
        ensure_dml("DELETE FROM [UTB001_戸主]")
    with pytest.raises(DatabaseError):
        ensure_dml("DROP TABLE [UTB001_戸主]")
    with pytest.raises(DatabaseError):
        ensure_dml("UPDATE [UTB001_戸主] SET [氏名]='x'; DROP TABLE t")


def test_request_state_machine_and_approval(tmp_path: Path) -> None:
    settings = Settings(
        write_store_directory=str(tmp_path / "store"),
        write_request_ttl_seconds=600,
        timezone="Asia/Tokyo",
    )
    store = RequestStore(settings)
    record = store.insert(
        {
            "operation_type": "update_household",
            "target_type": "household",
            "target_id": "1",
            "database_environment": "preview",
            "created_at": "2026-12-31T12:00:00+09:00",
            "expires_at": "2099-12-31T12:10:00+09:00",
            "requested_changes": {"phone": "0399998888"},
            "original_snapshot": {"phone": "0311112222"},
            "preview": {"changes": [], "warnings": []},
        }
    )
    request_id = record["request_id"]
    with pytest.raises(AppError) as exc:
        approval_service.approve_request(settings, request_id, "wrong", execute=False)
    assert exc.value.error_code == "APPROVAL_REQUIRED"
    approved = approval_service.approve_request(settings, request_id, request_id, execute=False)
    assert approved["request_status"] == "approved"
    with pytest.raises(AppError):
        store.transition(request_id, "pending")
    approval_service.reject_request  # noqa: B018 - imported for API presence
    cancelled = store.get(request_id)
    assert cancelled["requested_changes"]["phone"] == "0399998888"


def test_reject_and_cancel(tmp_path: Path) -> None:
    settings = Settings(write_store_directory=str(tmp_path / "store"), timezone="Asia/Tokyo")
    store = RequestStore(settings)
    first = store.insert(
        {
            "operation_type": "update_household",
            "target_type": "household",
            "target_id": "1",
            "database_environment": "preview",
            "created_at": "2026-12-31T12:00:00+09:00",
            "expires_at": "2099-12-31T12:10:00+09:00",
            "requested_changes": {"address1": "B"},
            "original_snapshot": {"address1": "A"},
            "preview": {"changes": [], "warnings": []},
        }
    )
    rejected = approval_service.reject_request(settings, first["request_id"])
    assert rejected["request_status"] == "rejected"
    second = store.insert(
        {
            "operation_type": "update_household",
            "target_type": "household",
            "target_id": "1",
            "database_environment": "preview",
            "created_at": "2026-12-31T12:01:00+09:00",
            "expires_at": "2099-12-31T12:11:00+09:00",
            "requested_changes": {"address1": "C"},
            "original_snapshot": {"address1": "A"},
            "preview": {"changes": [], "warnings": []},
        }
    )
    cancelled = change_request_service.cancel_change_request(settings, second["request_id"])
    assert cancelled["request_status"] == "cancelled"
    with pytest.raises(AppError):
        approval_service.approve_request(
            settings, second["request_id"], second["request_id"], execute=False
        )


def test_expired_request_cannot_be_approved(tmp_path: Path) -> None:
    settings = Settings(write_store_directory=str(tmp_path / "store"), timezone="Asia/Tokyo")
    store = RequestStore(settings)
    record = store.insert(
        {
            "operation_type": "update_household",
            "target_type": "household",
            "target_id": "1",
            "database_environment": "preview",
            "created_at": "2020-01-01T00:00:00+09:00",
            "expires_at": "2020-01-01T00:10:00+09:00",
            "requested_changes": {"phone": "1"},
            "original_snapshot": {"phone": "2"},
            "preview": {"changes": [], "warnings": []},
        }
    )
    loaded = store.get(record["request_id"])
    assert loaded["status"] == "expired"
    with pytest.raises(AppError) as exc:
        approval_service.approve_request(
            settings, record["request_id"], record["request_id"], execute=False
        )
    assert exc.value.error_code in {"REQUEST_EXPIRED", "REQUEST_ALREADY_EXECUTED"}


def test_conflict_detection() -> None:
    detect_conflict({"phone": "1", "address1": "A"}, {"phone": "1", "address1": "A"})
    with pytest.raises(AppError) as exc:
        detect_conflict({"phone": "1"}, {"phone": "2"})
    assert exc.value.error_code == "WRITE_CONFLICT"
    with pytest.raises(AppError):
        detect_conflict({"phone": "1"}, None)


def test_japanese_text_is_preserved() -> None:
    for sample in ("髙", "﨑", "邊", "邉", "齋", "齊", "釋", "𠮷"):
        assert validate_text(sample, field_label="氏名", max_length=22) == sample
    with pytest.raises(AppError) as exc:
        validate_text("あ" * 23, field_label="氏名", max_length=22)
    assert exc.value.error_code == "FIELD_TOO_LONG"


def test_amount_rejects_float_and_negative() -> None:
    with pytest.raises(AppError):
        change_request_service._parse_amount(1.5)
    with pytest.raises(AppError):
        change_request_service._parse_amount(-1)
    with pytest.raises(AppError):
        change_request_service._parse_amount(0)
    assert change_request_service._parse_amount(1) == 1
    assert change_request_service._parse_amount(10000) == 10000
    assert change_request_service._parse_amount(100000) == 100000


def test_mcp_capabilities_default_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("JIIN_WRITE_ENABLED", raising=False)
    monkeypatch.setenv("JIIN_WRITE_MODE", "disabled")
    result = change_requests.get_write_capabilities()
    assert result["status"] == "ok"
    assert result["data"]["write_enabled"] is False
    assert result["data"]["database_modified"] is False


def test_list_change_requests_omits_personal_data(tmp_path: Path) -> None:
    settings = Settings(write_store_directory=str(tmp_path / "store"), timezone="Asia/Tokyo")
    RequestStore(settings).insert(
        {
            "operation_type": "update_household",
            "target_type": "household",
            "target_id": "1",
            "database_environment": "preview",
            "created_at": "2026-12-31T12:00:00+09:00",
            "expires_at": "2099-01-01T00:00:00+09:00",
            "requested_changes": {"name": "山田太郎"},
            "original_snapshot": {"name": "山田花子"},
            "preview": {"target": {"name": "山田太郎"}, "changes": [], "warnings": []},
        }
    )
    listed = change_request_service.list_change_requests(settings)
    dumped = str(listed)
    assert "山田太郎" not in dumped
    assert listed["returned_count"] == 1


def test_approve_cli_loads_env_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    store = tmp_path / "store"
    store.mkdir()
    (tmp_path / ".env").write_text(
        f"JIIN_WRITE_STORE_DIRECTORY='{store}'\nJIIN_TIMEZONE=Asia/Tokyo\n",
        encoding="utf-8",
    )
    settings = Settings(write_store_directory=str(store), timezone="Asia/Tokyo")
    record = RequestStore(settings).insert(
        {
            "operation_type": "create_family_member",
            "target_type": "family",
            "target_id": "1",
            "database_environment": "preview",
            "created_at": "2026-12-31T12:00:00+09:00",
            "expires_at": "2099-01-01T00:00:00+09:00",
            "requested_changes": {"name": "山田太郎", "name_kana": "ヤマダタロウ"},
            "original_snapshot": {"household_id": 1},
            "preview": {"target": {"name": "山田太郎"}, "changes": [], "warnings": []},
        }
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("JIIN_WRITE_STORE_DIRECTORY", raising=False)
    monkeypatch.delenv("JIIN_TIMEZONE", raising=False)
    assert approve_main(["list"]) == 0
    output = capsys.readouterr().out
    assert record["request_id"] in output
    assert "create_family_member" in output
