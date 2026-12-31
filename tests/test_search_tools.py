"""検索ツールの単体テスト。リポジトリをモックし、架空データだけを使う。"""

from datetime import date

import pytest

from jiin_mcp.config import Settings
from jiin_mcp.services import deceased_service, member_service, memorial_service
from jiin_mcp.tools import deceased, members, memorials


def _settings(**overrides: object) -> Settings:
    values = {
        "db_enabled": True,
        "db_path": r"C:\dummy.mdb",
        "search_enabled": True,
        "member_search_enabled": True,
        "deceased_search_enabled": True,
        "memorial_search_enabled": True,
        "allow_contact_details": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


MEMBER = {
    "member_id": "H1",
    "household_id": "1",
    "name": "山田太郎",
    "name_kana": "ﾔﾏﾀﾞﾀﾛｳ",
    "is_householder": True,
    "relationship": "戸主",
    "membership_status": "門信徒",
    "postal_code": "000-0000",
    "address": "架空県架空市",
    "phone": "000-0000-0000",
    "mobile": "000-0000-0001",
}

DECEASED = {
    "deceased_id": "F10",
    "kakocho_id": "F10",
    "household_id": "1",
    "secular_name": "山田花子",
    "secular_name_kana": "ﾔﾏﾀﾞﾊﾅｺ",
    "dharma_name": "釋尼善心",
    "dharma_name_kana": "ｼｬｸﾆｾﾞﾝｼﾝ",
    "death_date": "2021-05-20",
    "death_year": 2021,
    "age_at_death": 85,
    "age_at_death_unit": "歳",
    "relationship": "母",
    "death_date_incomplete": False,
    "memorial_notice_excluded": False,
    "householder_id": "H1",
    "householder_name": "山田太郎",
}


def test_search_disabled_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(members, "load_settings", lambda: Settings())
    result = members.search_members(name="山田太郎")
    assert result["status"] == "error"
    assert result["error_code"] == "SEARCH_DISABLED"


def test_member_search_requires_condition() -> None:
    with pytest.raises(Exception) as exc:
        member_service.search_members(_settings())
    assert exc.value.error_code == "SEARCH_CONDITION_REQUIRED"


def test_member_search_and_pagination(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_search(settings: Settings, **kwargs: object) -> list[dict[str, object]]:
        captured.update(kwargs)
        return [MEMBER, {**MEMBER, "member_id": "F2", "is_householder": False}]

    monkeypatch.setattr(member_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(member_service.member_repository, "search_members", fake_search)
    result = member_service.search_members(_settings(), name="山田", match_type="prefix", limit=1)
    assert result["returned_count"] == 1
    assert result["has_more"] is True
    assert "address" not in result["members"][0]
    assert captured["name"] == "山田"


def test_duplicate_names_are_distinguished_by_id(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [
        {**MEMBER, "member_id": "H1"},
        {**MEMBER, "member_id": "H2", "household_id": "2"},
    ]
    monkeypatch.setattr(member_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(
        member_service.member_repository, "search_members", lambda settings, **kwargs: rows
    )
    result = member_service.search_members(_settings(), name="山田太郎", match_type="exact")
    assert [item["member_id"] for item in result["members"]] == ["H1", "H2"]


def test_contact_details_require_server_permission(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(member_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(
        member_service.member_repository,
        "get_member",
        lambda settings, member_id, **kwargs: MEMBER,
    )
    denied = None
    try:
        member_service.get_member(_settings(), "H1", include_contact_details=True)
    except Exception as exc:
        denied = exc
    assert denied is not None
    assert denied.error_code == "CONTACT_ACCESS_DENIED"
    allowed = member_service.get_member(
        _settings(allow_contact_details=True), "H1", include_contact_details=True
    )
    assert allowed["address"] == "架空県架空市"
    hidden = member_service.get_member(_settings(allow_contact_details=True), "H1")
    assert "address" not in hidden


def test_address_search_requires_contact_permission() -> None:
    with pytest.raises(Exception) as exc:
        member_service.search_members(_settings(), address="己斐")
    assert exc.value.error_code == "CONTACT_ACCESS_DENIED"


def test_limit_cannot_exceed_max() -> None:
    with pytest.raises(Exception) as exc:
        member_service.search_members(_settings(), name="山田", limit=51)
    assert exc.value.error_code == "INVALID_LIMIT"


def test_household_and_family(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(member_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(
        member_service.household_repository,
        "get_household",
        lambda settings, household_id, **kwargs: {
            "household_id": "1",
            "householder_id": "H1",
            "householder_name": "山田太郎",
            "householder_name_kana": "ﾔﾏﾀﾞﾀﾛｳ",
            "household_type": "門信徒",
            "membership_status": "門信徒",
            "family_count": 2,
            "postal_code": "000-0000",
            "address": "架空県架空市",
            "phone": "000-0000-0000",
            "mobile": None,
        },
    )
    household = member_service.get_household(_settings(), "1")
    assert household["householder_name"] == "山田太郎"
    assert "address" not in household

    monkeypatch.setattr(
        member_service.household_repository,
        "list_household_members",
        lambda settings, household_id, **kwargs: [
            {
                "member_id": "H1",
                "name": "山田太郎",
                "name_kana": "ﾔﾏﾀﾞﾀﾛｳ",
                "relationship": "戸主",
                "is_householder": True,
                "life_status": "unknown",
            }
        ],
    )
    family = member_service.list_household_members(_settings(), "1")
    assert family["members"][0]["is_householder"] is True


def test_include_deceased_requires_kakocho_permission() -> None:
    with pytest.raises(Exception) as exc:
        member_service.list_household_members(
            _settings(deceased_search_enabled=False), "1", include_deceased=True
        )
    assert exc.value.error_code == "DECEASED_SEARCH_DISABLED"


def test_deceased_search_by_various_conditions(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    def fake_search(settings: Settings, **kwargs: object) -> list[dict[str, object]]:
        captured.update(kwargs)
        return [DECEASED]

    monkeypatch.setattr(deceased_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(deceased_service.deceased_repository, "search_deceased", fake_search)

    by_name = deceased_service.search_deceased(_settings(), secular_name="山田花子")
    assert by_name["deceased"][0]["dharma_name"] == "釋尼善心"
    deceased_service.search_deceased(_settings(), dharma_name="善", match_type="partial")
    deceased_service.search_deceased(_settings(), death_date="2021-05-20")
    assert captured["death_date"] == date(2021, 5, 20)
    deceased_service.search_deceased(_settings(), death_year=2021)
    deceased_service.search_deceased(_settings(), death_month=8, death_day=6)
    deceased_service.search_deceased(_settings(), death_day=20)
    deceased_service.search_deceased(
        _settings(), death_date_from="2021-01-01", death_date_to="2021-12-31"
    )
    deceased_service.search_deceased(_settings(), household_id="1")


def test_deceased_without_dharma_name_or_age(monkeypatch: pytest.MonkeyPatch) -> None:
    row = {**DECEASED, "dharma_name": None, "age_at_death": None, "death_date": None}
    monkeypatch.setattr(deceased_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(
        deceased_service.deceased_repository, "get_deceased", lambda settings, deceased_id: row
    )
    result = deceased_service.get_deceased(_settings(), "F10")
    assert result["dharma_name"] is None
    assert result["age_at_death"] is None
    assert result["householder_name"] == "山田太郎"


def test_memorial_search_uses_calculated_source(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(memorial_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(
        memorial_service.deceased_repository,
        "search_deceased",
        lambda settings, **kwargs: [DECEASED],
    )
    monkeypatch.setattr(
        memorial_service.deceased_repository,
        "fetch_deceased_batch",
        lambda settings, **kwargs: [DECEASED],
    )
    result = memorial_service.search_memorial_services(
        _settings(), target_year=2027, memorial_year=7
    )
    assert result["memorials"][0]["memorial_name"] == "七回忌"
    assert result["memorials"][0]["memorial_date"] == "2027-05-20"
    assert result["memorials"][0]["source"] == "calculated"
    assert result["memorials"][0]["reservation_status"] is None


def test_memorial_schedule(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(memorial_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(
        memorial_service.deceased_repository,
        "get_deceased",
        lambda settings, deceased_id: DECEASED,
    )
    result = memorial_service.get_memorial_schedule(_settings(), "F10")
    names = [item["memorial_name"] for item in result["schedule"]]
    assert names[0] == "一周忌"
    assert "五十回忌" in names


def test_tool_wrappers_return_structured_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(deceased, "load_settings", lambda: Settings())
    monkeypatch.setattr(memorials, "load_settings", lambda: Settings())
    assert deceased.search_deceased(secular_name="山田花子")["error_code"] == "SEARCH_DISABLED"
    assert memorials.search_memorial_services(2027)["error_code"] == "SEARCH_DISABLED"
