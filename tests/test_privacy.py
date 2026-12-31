"""連絡先取得の最小化とログの個人情報非出力。"""

from __future__ import annotations

import logging

import pytest

from jiin_mcp.config import Settings
from jiin_mcp.repositories import household_repository, member_repository
from jiin_mcp.services import member_service


def _settings(**overrides: object) -> Settings:
    values = {
        "db_enabled": True,
        "db_path": r"C:\dummy.mdb",
        "search_enabled": True,
        "member_search_enabled": True,
        "allow_contact_details": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def test_get_member_sql_omits_contact_columns_when_not_requested(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[str] = []

    def fake_fetch_one(settings: Settings, sql: str, params: object = ()) -> dict[str, object]:
        captured.append(sql)
        return {
            "household_id": 1,
            "person_name": "架空戸主",
            "person_kana": "ｶｸｳ",
            "relationship": "戸主",
            "ledger_class": 1,
        }

    monkeypatch.setattr(member_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(member_repository, "fetch_one", fake_fetch_one)
    monkeypatch.setattr(member_repository, "load_ledger_labels", lambda settings: {1: "門信徒"})
    result = member_service.get_member(_settings(allow_contact_details=True), "H1")
    assert "address" not in result
    joined = "\n".join(captured)
    assert "住所1" not in joined
    assert "電話" not in joined
    assert "携帯" not in joined


def test_get_member_sql_includes_contact_only_when_permitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[str] = []

    def fake_fetch_one(settings: Settings, sql: str, params: object = ()) -> dict[str, object]:
        captured.append(sql)
        return {
            "household_id": 1,
            "person_name": "架空戸主",
            "person_kana": "ｶｸｳ",
            "relationship": "戸主",
            "ledger_class": 1,
            "postal_code": "000-0000",
            "address1": "架空県",
            "address2": "架空市",
            "address3": None,
            "phone": "000-0000-0001",
            "mobile": None,
        }

    monkeypatch.setattr(member_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(member_repository, "fetch_one", fake_fetch_one)
    monkeypatch.setattr(member_repository, "load_ledger_labels", lambda settings: {1: "門信徒"})
    result = member_service.get_member(
        _settings(allow_contact_details=True), "H1", include_contact_details=True
    )
    assert result["phone"] == "000-0000-0001"
    joined = "\n".join(captured)
    assert "住所1" in joined
    assert "電話" in joined


def test_household_sql_omits_contact_when_not_requested(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[str] = []

    def fake_fetch_one(settings: Settings, sql: str, params: object = ()) -> dict[str, object]:
        captured.append(sql)
        if "COUNT(*)" in sql:
            return {"cnt": 0}
        return {
            "household_id": 1,
            "householder_name": "架空戸主",
            "householder_kana": "ｶｸｳ",
            "ledger_class": 1,
        }

    monkeypatch.setattr(member_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(household_repository, "fetch_one", fake_fetch_one)
    monkeypatch.setattr(household_repository, "load_ledger_labels", lambda settings: {1: "門信徒"})
    result = member_service.get_household(_settings(allow_contact_details=True), "1")
    assert "phone" not in result
    household_sql = captured[0]
    assert "住所1" not in household_sql
    assert "電話" not in household_sql


def test_family_address_table_is_not_queried_without_contact_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[str] = []

    def fake_fetch_one(settings: Settings, sql: str, params: object = ()) -> dict[str, object]:
        captured.append(sql)
        return {
            "family_id": 10,
            "household_id": 1,
            "person_name": "架空家族",
            "person_kana": "ｶｸｳ",
            "relationship": "長男",
            "family_class": 0,
            "ledger_class": 1,
        }

    monkeypatch.setattr(member_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(member_repository, "fetch_one", fake_fetch_one)
    monkeypatch.setattr(member_repository, "load_ledger_labels", lambda settings: {1: "門信徒"})
    member_service.get_member(_settings(allow_contact_details=True), "F10")
    joined = "\n".join(captured)
    assert "UTB003_家族住所" not in joined
    assert "住所1" not in joined


def test_contact_request_without_permission_does_not_query(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called = {"count": 0}

    def boom(*args: object, **kwargs: object) -> None:
        called["count"] += 1
        raise AssertionError("権限確認前にデータベースへアクセスしてはいけません")

    monkeypatch.setattr(member_service, "verify_search_mapping", boom)
    monkeypatch.setattr(member_repository, "get_member", boom)
    with pytest.raises(Exception) as exc:
        member_service.get_member(_settings(), "H1", include_contact_details=True)
    assert exc.value.error_code == "CONTACT_ACCESS_DENIED"
    assert called["count"] == 0


def test_repository_default_does_not_load_contact(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: list[str] = []

    def fake_fetch_one(settings: Settings, sql: str, params: object = ()) -> dict[str, object]:
        captured.append(sql)
        return {
            "household_id": 1,
            "person_name": "架空戸主",
            "person_kana": "ｶｸｳ",
            "relationship": "戸主",
            "ledger_class": 1,
        }

    monkeypatch.setattr(member_repository, "fetch_one", fake_fetch_one)
    monkeypatch.setattr(member_repository, "load_ledger_labels", lambda settings: {1: "門信徒"})
    row = member_repository.get_member(_settings(), "H1")
    assert row is not None
    assert "address" not in row
    assert "phone" not in row
    assert "住所1" not in captured[0]


def test_error_logs_do_not_include_sql_parameters(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    secret = "秘密の検索語"

    def boom(settings: Settings, sql: str, params: object = ()) -> list[dict[str, object]]:
        raise RuntimeError(secret)

    monkeypatch.setattr(member_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(member_repository, "fetch_all", boom)
    monkeypatch.setattr(member_repository, "load_ledger_labels", lambda settings: {})
    with caplog.at_level(logging.INFO), pytest.raises(RuntimeError):
        member_service.search_members(
            _settings(allow_contact_details=True), name=secret, match_type="exact"
        )
    assert secret not in caplog.text
