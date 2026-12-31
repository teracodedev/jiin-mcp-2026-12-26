"""連絡先権限の組み合わせ。"""

import pytest

from jiin_mcp.config import Settings
from jiin_mcp.services import member_service
from jiin_mcp.services.validation import require_contact_permission


def test_contact_permission_matrix() -> None:
    denied = Settings(allow_contact_details=False)
    allowed = Settings(allow_contact_details=True)
    assert require_contact_permission(denied, False) is False
    assert require_contact_permission(allowed, False) is False
    assert require_contact_permission(allowed, True) is True
    with pytest.raises(Exception) as exc:
        require_contact_permission(denied, True)
    assert exc.value.error_code == "CONTACT_ACCESS_DENIED"


def test_search_permission_is_checked_before_database(monkeypatch: pytest.MonkeyPatch) -> None:
    called = {"db": 0}

    def boom(*args: object, **kwargs: object) -> None:
        called["db"] += 1
        raise AssertionError("権限確認より前にデータベースへアクセスしています")

    monkeypatch.setattr(member_service, "verify_search_mapping", boom)
    settings = Settings(search_enabled=False, member_search_enabled=True)
    with pytest.raises(Exception) as exc:
        member_service.search_members(settings, name="架空")
    assert exc.value.error_code == "SEARCH_DISABLED"
    assert called["db"] == 0
