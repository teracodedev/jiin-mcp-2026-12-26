"""架空データによる護持会費テスト。"""

import pytest
from finance_support import finance_settings

from jiin_mcp.config import Settings
from jiin_mcp.errors import AppError
from jiin_mcp.services import membership_fee_service


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    return finance_settings(tmp_path_factory, "fees")


def test_status_does_not_mark_unpaid_without_billing(settings: Settings) -> None:
    paid = membership_fee_service.get_membership_fee_status(
        settings, household_id=1, fiscal_year=2026, as_of_date="2026-12-31"
    )
    missing = membership_fee_service.get_membership_fee_status(
        settings, household_id=2, fiscal_year=2026, as_of_date="2026-12-31"
    )
    assert paid["paid_amount"] == 10000
    assert paid["payment_status"] == "needs_review"
    assert paid["expected_amount"] is None
    assert missing["payment_status"] == "no_payment_record"
    assert missing["outstanding_amount"] is None


def test_summary_does_not_invent_collection_rate(settings: Settings) -> None:
    summary = membership_fee_service.get_membership_fee_summary(
        settings, fiscal_year=2026, as_of_date="2026-12-31"
    )
    assert summary["paid_total"] == 10000
    assert summary["collection_rate"] is None
    assert summary["unpaid_households"] is None
    assert "収納率" in summary["note"] or "算出していません" in summary["note"]


def test_search_distinguishes_missing_records(settings: Settings) -> None:
    result = membership_fee_service.search_membership_fee_status(
        settings, fiscal_year=2026, payment_status="no_payment_record", limit=10
    )
    ids = {item["household_id"] for item in result["households"]}
    assert "1" not in ids
    assert "2" in ids
    assert all(item["payment_status"] == "no_payment_record" for item in result["households"])
    assert all(item["outstanding_amount"] is None for item in result["households"])


def test_unpaid_search_requires_dedicated_permission(settings: Settings) -> None:
    blocked = settings.__class__(**{**settings.__dict__, "unpaid_details_enabled": False})
    with pytest.raises(AppError) as exc:
        membership_fee_service.search_membership_fee_status(
            blocked, fiscal_year=2026, payment_status="unpaid"
        )
    assert exc.value.error_code == "UNPAID_DETAILS_DISABLED"


def test_category_required(settings: Settings) -> None:
    broken = settings.__class__(**{**settings.__dict__, "membership_fee_category_ids": ()})
    with pytest.raises(AppError) as exc:
        membership_fee_service.get_membership_fee_status(broken, household_id=1, fiscal_year=2026)
    assert exc.value.error_code == "FEE_CATEGORY_NOT_CONFIGURED"
