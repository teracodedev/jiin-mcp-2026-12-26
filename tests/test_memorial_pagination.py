"""年忌法要検索のページネーション回帰テスト。"""

from __future__ import annotations

import pytest

from jiin_mcp.config import Settings
from jiin_mcp.services import memorial_service


def _settings(**overrides: object) -> Settings:
    values = {
        "db_enabled": True,
        "db_path": r"C:\dummy.mdb",
        "search_enabled": True,
        "deceased_search_enabled": True,
        "memorial_search_enabled": True,
        "member_search_enabled": False,
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


def _row(index: int) -> dict[str, object]:
    return {
        "deceased_id": f"F{index}",
        "secular_name": f"架空{index}",
        "dharma_name": None,
        "death_date": "2024-05-20",
        "death_year": 2024,
        "age_at_death": None,
        "household_id": str(index),
        "memorial_notice_excluded": False,
        "householder_name": None,
        "family_id": index,
    }


def _install_repo(monkeypatch: pytest.MonkeyPatch, total: int) -> None:
    rows = [_row(index) for index in range(1, total + 1)]

    def fake_search(settings: Settings, **kwargs: object) -> list[dict[str, object]]:
        limit = int(kwargs.get("limit") or 10)
        offset = int(kwargs.get("offset") or 0)
        after = kwargs.get("after_family_id")
        selected = rows
        if after is not None:
            selected = [row for row in rows if int(row["family_id"]) > int(after)]
            offset = 0
        sliced = selected[offset : offset + limit + 1]
        return sliced

    def fake_batch(
        settings: Settings,
        *,
        batch_size: int,
        after_household_id: int | None = None,
        after_family_id: int | None = None,
        **kwargs: object,
    ) -> list[dict[str, object]]:
        selected = rows
        if after_family_id is not None:
            selected = [row for row in rows if int(row["family_id"]) > after_family_id]
        return selected[:batch_size]

    monkeypatch.setattr(memorial_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(memorial_service.deceased_repository, "search_deceased", fake_search)
    monkeypatch.setattr(
        memorial_service.deceased_repository,
        "fetch_deceased_batch",
        fake_batch,
        raising=False,
    )


@pytest.mark.parametrize(
    "total",
    [0, 1, 9, 10, 11, 49, 50, 51, 500, 501, 1999, 2000, 2001, 2200, 5000, 10000],
)
def test_memorial_pages_cover_all_matches(monkeypatch: pytest.MonkeyPatch, total: int) -> None:
    _install_repo(monkeypatch, total)
    settings = _settings()
    collected: list[str] = []
    offset = 0
    cursor = None
    pages = 0
    while True:
        pages += 1
        assert pages < 2000
        kwargs: dict[str, object] = {
            "target_year": 2025,
            "memorial_year": 1,
            "limit": 50,
        }
        if cursor:
            kwargs["cursor"] = cursor
        else:
            kwargs["offset"] = offset
        result = memorial_service.search_memorial_services(settings, **kwargs)  # type: ignore[arg-type]
        ids = [item["deceased_id"] for item in result["memorials"]]
        collected.extend(ids)
        assert result["returned_count"] == len(ids)
        assert result["limit"] == 50
        if total == 0:
            assert result["returned_count"] == 0
            assert result["has_more"] is False
            break
        if not result["has_more"]:
            break
        assert result.get("truncated") in {None, False}
        cursor = result.get("next_cursor")
        offset = int(result.get("next_offset") or (offset + result["returned_count"]))
        if cursor is None and offset > settings.search_max_offset:
            raise AssertionError("続きがあるのに offset 上限で取得を打ち切っています。")
    assert collected == [f"F{index}" for index in range(1, total + 1)]
    assert len(collected) == len(set(collected))


def test_first_middle_last_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_repo(monkeypatch, 120)
    settings = _settings(search_max_offset=500)
    first = memorial_service.search_memorial_services(
        settings, target_year=2025, memorial_year=1, limit=50, offset=0
    )
    middle = memorial_service.search_memorial_services(
        settings, target_year=2025, memorial_year=1, limit=50, offset=50
    )
    last = memorial_service.search_memorial_services(
        settings, target_year=2025, memorial_year=1, limit=50, offset=100
    )
    assert [item["deceased_id"] for item in first["memorials"]] == [f"F{i}" for i in range(1, 51)]
    assert first["has_more"] is True
    assert [item["deceased_id"] for item in middle["memorials"]] == [
        f"F{i}" for i in range(51, 101)
    ]
    assert last["returned_count"] == 20
    assert last["has_more"] is False


def test_next_offset_is_cumulative_without_cursor(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_repo(monkeypatch, 120)
    settings = _settings()
    first = memorial_service.search_memorial_services(
        settings, target_year=2025, memorial_year=1, limit=50, offset=0
    )
    second = memorial_service.search_memorial_services(
        settings, target_year=2025, memorial_year=1, limit=50, offset=50
    )
    third = memorial_service.search_memorial_services(
        settings, target_year=2025, memorial_year=1, limit=50, offset=100
    )
    assert first["next_offset"] == 50
    assert second["next_offset"] == 100
    assert third["next_offset"] is None
    cursor_page = memorial_service.search_memorial_services(
        settings,
        target_year=2025,
        memorial_year=1,
        limit=50,
        cursor=first["next_cursor"],
    )
    assert cursor_page["next_offset"] is None
    assert [item["deceased_id"] for item in cursor_page["memorials"]] == [
        f"F{i}" for i in range(51, 101)
    ]


def test_review_items_are_paginated(monkeypatch: pytest.MonkeyPatch) -> None:
    rows = []
    for index in range(1, 13):
        rows.append(
            {
                "deceased_id": f"F{index}",
                "secular_name": f"架空{index}",
                "dharma_name": None,
                "death_date": "2024-02-29",
                "death_year": 2024,
                "age_at_death": None,
                "household_id": str(index),
                "memorial_notice_excluded": False,
                "householder_name": None,
                "family_id": index,
            }
        )

    def fake_batch(
        settings: Settings,
        *,
        batch_size: int,
        after_household_id: int | None = None,
        after_family_id: int | None = None,
        **kwargs: object,
    ) -> list[dict[str, object]]:
        selected = rows
        if after_family_id is not None:
            selected = [row for row in rows if int(row["family_id"]) > after_family_id]
        return selected[:batch_size]

    monkeypatch.setattr(memorial_service, "verify_search_mapping", lambda settings: None)
    monkeypatch.setattr(
        memorial_service.deceased_repository, "fetch_deceased_batch", fake_batch, raising=False
    )
    settings = _settings(memorial_leap_day="review")
    first = memorial_service.search_memorial_services(
        settings, target_year=2025, target_month=2, memorial_year=1, limit=10
    )
    second = memorial_service.search_memorial_services(
        settings,
        target_year=2025,
        target_month=2,
        memorial_year=1,
        limit=10,
        review_offset=10,
    )
    assert first["needs_review_count"] == 12
    assert first["needs_review_returned_count"] == 10
    assert first["needs_review_has_more"] is True
    assert first["needs_review_next_offset"] == 10
    assert second["needs_review_returned_count"] == 2
    assert second["needs_review_has_more"] is False
    assert second["needs_review_offset"] == 10


def test_limit_cannot_exceed_max(monkeypatch: pytest.MonkeyPatch) -> None:
    _install_repo(monkeypatch, 10)
    with pytest.raises(Exception) as exc:
        memorial_service.search_memorial_services(
            _settings(), target_year=2025, memorial_year=1, limit=51
        )
    assert exc.value.error_code == "INVALID_LIMIT"
