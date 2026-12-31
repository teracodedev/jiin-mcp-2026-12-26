"""家族個別の住所・電話番号検索。架空データのみを使う。"""

from __future__ import annotations

import pytest
from access_support import BASE_SCHEMA, prepare_access_db

from jiin_mcp.config import Settings
from jiin_mcp.services import member_service

FAMILY_SCHEMA = [
    *BASE_SCHEMA,
    "INSERT INTO [UTB001_戸主] ([台帳ID],[氏名],[ﾌﾘｶﾞﾅ],[台帳区分],[〒],[住所1],[電話],[携帯]) "
    "VALUES (1, '山田　太郎', 'ﾔﾏﾀﾞ ﾀﾛｳ', 1, '000-0000', "
    "'テスト住所A', '000-0000-0001', '000-0000-1001')",
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[氏名],[ﾌﾘｶﾞﾅ],[家族区分],[続柄]) "
    "VALUES (10, 1, '山田　花子', 'ﾔﾏﾀﾞ ﾊﾅｺ', 0, '妻')",
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[氏名],[ﾌﾘｶﾞﾅ],[家族区分],[続柄]) "
    "VALUES (11, 1, '山田　一郎', 'ﾔﾏﾀﾞ ｲﾁﾛｳ', 0, '長男')",
    "INSERT INTO [UTB003_家族住所] ([家族ID],[〒],[住所1],[電話],[携帯]) "
    "VALUES (11, '000-0001', 'テスト住所B', '000-0000-0002', '000-0000-2002')",
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[氏名],[家族区分],[続柄]) "
    "VALUES (12, 1, '山田　次郎', 0, '次男')",
    "INSERT INTO [UTB003_家族住所] ([家族ID],[住所1],[電話]) "
    "VALUES (12, 'テスト住所B', '000-0000-0002')",
]


@pytest.fixture(scope="module")
def family_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return prepare_access_db(tmp_path_factory, "family_contact", FAMILY_SCHEMA)


def _ids(settings: Settings, **kwargs: object) -> list[str]:
    result = member_service.search_members(settings, **kwargs)  # type: ignore[arg-type]
    return [item["member_id"] for item in result["members"]]


def test_household_address_search_does_not_include_separated_family(
    family_settings: Settings,
) -> None:
    ids = _ids(family_settings, address="テスト住所A")
    assert "H1" in ids
    assert "F10" in ids
    assert "F11" not in ids
    assert "F12" not in ids


def test_family_address_search(family_settings: Settings) -> None:
    ids = _ids(family_settings, address="テスト住所B")
    assert ids == ["F11", "F12"] or set(ids) == {"F11", "F12"}
    assert "H1" not in ids
    assert "F10" not in ids


def test_household_phone_search(family_settings: Settings) -> None:
    ids = _ids(family_settings, phone="000-0000-0001")
    assert "H1" in ids
    assert "F10" in ids
    assert "F11" not in ids


def test_family_phone_and_mobile_search(family_settings: Settings) -> None:
    assert set(_ids(family_settings, phone="00000000002")) == {"F11", "F12"}
    assert _ids(family_settings, phone="000-0000-2002") == ["F11"]


def test_phone_prefix_is_not_partial(family_settings: Settings) -> None:
    assert "H1" in _ids(family_settings, phone="000-0000-00", match_type="prefix")
    assert _ids(family_settings, phone="0002", match_type="prefix") == []


def test_name_and_phone_and_search(family_settings: Settings) -> None:
    assert _ids(family_settings, name="山田一郎", phone="000-0000-0002") == ["F11"]
    assert _ids(family_settings, name="山田花子", phone="000-0000-0002") == []


def test_null_family_contact_falls_back_for_cohabiting(family_settings: Settings) -> None:
    detail = member_service.get_member(family_settings, "F10", include_contact_details=True)
    assert detail["address"] == "テスト住所A"
    assert detail["phone"] == "000-0000-0001"
    assert detail["contact_source"] == "household"


def test_separated_family_uses_individual_contact(family_settings: Settings) -> None:
    detail = member_service.get_member(family_settings, "F11", include_contact_details=True)
    assert detail["address"] == "テスト住所B"
    assert detail["phone"] == "000-0000-0002"
    assert detail["mobile"] == "000-0000-2002"
    assert detail["contact_source"] == "family"


def test_contact_search_requires_permission(family_settings: Settings) -> None:
    denied = Settings(
        db_enabled=True,
        db_path=family_settings.db_path,
        search_enabled=True,
        member_search_enabled=True,
        allow_contact_details=False,
    )
    with pytest.raises(Exception) as exc:
        member_service.search_members(denied, address="テスト住所B")
    assert exc.value.error_code == "CONTACT_ACCESS_DENIED"


def test_search_results_are_unique(family_settings: Settings) -> None:
    ids = _ids(family_settings, address="テスト住所")
    assert len(ids) == len(set(ids))
