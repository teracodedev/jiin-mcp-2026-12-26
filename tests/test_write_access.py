"""架空MDBでの登録・更新。本番データベースは使わない。"""

from __future__ import annotations

from pathlib import Path

import pytest
from write_support import skip_without_access, write_settings

from jiin_mcp.database.query import fetch_one
from jiin_mcp.database.write_connection import read_settings_for_write
from jiin_mcp.errors import AppError
from jiin_mcp.services import approval_service, change_request_service
from jiin_mcp.services.write_service import execute_approved_request


def _approve(settings: object, request_id: str) -> dict[str, object]:
    return approval_service.approve_request(settings, request_id, request_id, execute=True)


def test_preview_does_not_modify_database(tmp_path: Path) -> None:
    skip_without_access()
    from dataclasses import replace

    settings = write_settings(tmp_path, write_mode="preview")
    settings = replace(settings, db_path=settings.test_db_path)
    before = fetch_one(
        settings,
        "SELECT [電話] AS phone FROM [UTB001_戸主] WHERE [台帳ID] = 1",
    )
    result = change_request_service.prepare_update_household(settings, 1, phone="0399998888")
    after = fetch_one(
        settings,
        "SELECT [電話] AS phone FROM [UTB001_戸主] WHERE [台帳ID] = 1",
    )
    assert result["request_status"] == "pending"
    assert result["database_modified"] is False
    assert before == after
    approved = approval_service.approve_request(
        settings, result["request_id"], result["request_id"], execute=True
    )
    assert approved["database_modified"] is False
    still = fetch_one(
        settings,
        "SELECT [電話] AS phone FROM [UTB001_戸主] WHERE [台帳ID] = 1",
    )
    assert still == before


def test_update_household_phone_and_address(tmp_path: Path) -> None:
    skip_without_access()
    settings = write_settings(tmp_path)
    preview = change_request_service.prepare_update_household(
        settings, 1, phone="0399998888", address1="テスト住所B"
    )
    assert preview["database_modified"] is False
    result = _approve(settings, preview["request_id"])
    assert result["request_status"] == "verified"
    row = fetch_one(
        read_settings_for_write(settings),
        "SELECT [電話] AS phone, [住所1] AS address1 FROM [UTB001_戸主] WHERE [台帳ID] = 1",
    )
    assert row is not None
    assert row["phone"] == "0399998888"
    assert row["address1"] == "テスト住所B"
    with pytest.raises(AppError) as exc:
        execute_approved_request(settings, preview["request_id"])
    assert exc.value.error_code == "REQUEST_ALREADY_EXECUTED"


def test_conflict_after_preview(tmp_path: Path) -> None:
    skip_without_access()
    settings = write_settings(tmp_path)
    preview = change_request_service.prepare_update_household(settings, 1, address1="変更予定")
    other = change_request_service.prepare_update_household(settings, 1, address1="先に変更")
    _approve(settings, other["request_id"])
    with pytest.raises(AppError) as exc:
        _approve(settings, preview["request_id"])
    assert exc.value.error_code == "WRITE_CONFLICT"


def test_create_household_family_deceased_payment_cemetery(tmp_path: Path) -> None:
    skip_without_access()
    settings = write_settings(tmp_path)
    household = change_request_service.prepare_create_household(
        settings, name="佐藤次郎", name_kana="サトウジロウ", ledger_class=1
    )
    created = _approve(settings, household["request_id"])
    new_household_id = created["new_id"]
    family = change_request_service.prepare_create_family_member(
        settings,
        household_id=new_household_id,
        name="佐藤三郎",
        name_kana="サトウサブロウ",
        relationship="子",
    )
    preview_fields = {item["field"]: item for item in family["changes"]}
    assert preview_fields["name"]["after"] == "佐藤三郎"
    assert preview_fields["name_kana"]["after"] == "サトウサブロウ"
    assert preview_fields["name_kana"]["label"] == "フリガナ"
    assert preview_fields["relationship"]["after"] == "子"
    family_result = _approve(settings, family["request_id"])
    deceased = change_request_service.prepare_register_deceased(
        settings,
        household_id=1,
        existing_member_id=1,
        dharma_name="釋華",
        death_date="2020-01-02",
        age_at_death=70,
    )
    _approve(settings, deceased["request_id"])
    payment = change_request_service.prepare_register_payment(
        settings,
        household_id=1,
        category_id=1,
        payment_date="2026-12-31",
        amount=10000,
        payment_year=2026,
    )
    assert payment["duplicate_check"] == "no_candidate_found"
    _approve(settings, payment["request_id"])
    cemetery = change_request_service.prepare_create_cemetery_plot(
        settings, household_id=new_household_id, location_id=1, plot_name="新区画", fee=2000
    )
    _approve(settings, cemetery["request_id"])
    update_plot = change_request_service.prepare_update_cemetery_plot(
        settings, 1, fee=3500, plot_name="更新区画"
    )
    _approve(settings, update_plot["request_id"])
    correction = change_request_service.prepare_correct_payment(
        settings, transaction_id=1, reason="確認"
    )
    with pytest.raises(AppError) as exc:
        _approve(settings, correction["request_id"])
    assert exc.value.error_code == "PREVIEW_ONLY"
    assert family_result["verification_passed"] is True


def test_variant_characters_roundtrip(tmp_path: Path) -> None:
    skip_without_access()
    settings = write_settings(tmp_path)
    preview = change_request_service.prepare_update_household(settings, 1, name="髙﨑邊邉齋齊釋𠮷")
    _approve(settings, preview["request_id"])
    row = fetch_one(
        read_settings_for_write(settings),
        "SELECT [氏名] AS name FROM [UTB001_戸主] WHERE [台帳ID] = 1",
    )
    assert row is not None
    assert row["name"] == "髙﨑邊邉齋齊釋𠮷"


def test_backup_created_on_write(tmp_path: Path) -> None:
    skip_without_access()
    settings = write_settings(tmp_path)
    preview = change_request_service.prepare_update_household(settings, 1, mobile="08000001111")
    result = _approve(settings, preview["request_id"])
    backups = list(Path(settings.backup_directory).glob("jiin_backup_*.mdb"))
    assert result["backup_created"] is True
    assert backups
    assert backups[0].stat().st_size > 32


def test_payment_duplicate_candidate_is_not_auto_merged(tmp_path: Path) -> None:
    skip_without_access()
    settings = write_settings(tmp_path)
    first = change_request_service.prepare_register_payment(
        settings,
        household_id=1,
        category_id=1,
        payment_date="2026-12-31",
        amount=10000,
        payment_year=2026,
    )
    _approve(settings, first["request_id"])
    second = change_request_service.prepare_register_payment(
        settings,
        household_id=1,
        category_id=1,
        payment_date="2026-12-31",
        amount=10000,
        payment_year=2026,
    )
    assert second["duplicate_check"] == "candidates_found"
    assert second["request_status"] == "pending"


def test_production_mode_writes_primary_fictional_mdb(tmp_path: Path) -> None:
    skip_without_access()
    settings = write_settings(tmp_path, write_mode="production")
    from dataclasses import replace

    settings = replace(settings, db_path=settings.test_db_path, test_db_path="")
    preview = change_request_service.prepare_update_household(settings, 1, phone="0388887777")
    assert preview["database_modified"] is False
    result = _approve(settings, preview["request_id"])
    assert result["request_status"] == "verified"
    row = fetch_one(
        read_settings_for_write(settings),
        "SELECT [電話] AS phone FROM [UTB001_戸主] WHERE [台帳ID] = 1",
    )
    assert row is not None
    assert row["phone"] == "0388887777"


def test_unspecified_fields_are_not_cleared(tmp_path: Path) -> None:
    skip_without_access()
    settings = write_settings(tmp_path)
    preview = change_request_service.prepare_update_household(settings, 1, phone="0300000000")
    _approve(settings, preview["request_id"])
    row = fetch_one(
        read_settings_for_write(settings),
        "SELECT [住所1] AS address1, [電話] AS phone FROM [UTB001_戸主] WHERE [台帳ID] = 1",
    )
    assert row is not None
    assert row["phone"] == "0300000000"
    assert row["address1"] == "テスト住所A"
