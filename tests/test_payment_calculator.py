"""納付判定の単体テスト。入金なしを未納と決めつけない。"""

from datetime import date

from jiin_mcp.services.payment_calculator import (
    assess_payment,
    collection_rate,
    household_payment_rate,
)


def test_no_record_is_not_unpaid_without_obligation() -> None:
    result = assess_payment(
        eligible=None,
        expected_amount=None,
        paid_amount=0,
        payment_count=0,
        obligation_confirmed=False,
        payment_year_confirmed=False,
    )
    assert result.payment_status == "no_payment_record"
    assert result.outstanding_amount is None
    assert "未納とは判定できません" in (result.reason or "")


def test_paid_partial_overpaid_when_confirmed() -> None:
    paid = assess_payment(
        eligible=True,
        expected_amount=10000,
        paid_amount=10000,
        payment_count=1,
        exempt=False,
        obligation_confirmed=True,
        payment_year_confirmed=True,
    )
    partial = assess_payment(
        eligible=True,
        expected_amount=10000,
        paid_amount=4000,
        payment_count=1,
        exempt=False,
        obligation_confirmed=True,
        payment_year_confirmed=True,
    )
    over = assess_payment(
        eligible=True,
        expected_amount=10000,
        paid_amount=12000,
        payment_count=2,
        exempt=False,
        obligation_confirmed=True,
        payment_year_confirmed=True,
    )
    unpaid = assess_payment(
        eligible=True,
        expected_amount=10000,
        paid_amount=0,
        payment_count=0,
        exempt=False,
        due_date=date(2026, 12, 31),
        as_of=date(2027, 1, 1),
        obligation_confirmed=True,
        payment_year_confirmed=True,
    )
    not_due = assess_payment(
        eligible=True,
        expected_amount=10000,
        paid_amount=0,
        payment_count=0,
        exempt=False,
        due_date=date(2026, 12, 31),
        as_of=date(2026, 6, 1),
        obligation_confirmed=True,
        payment_year_confirmed=True,
    )
    assert paid.payment_status == "paid"
    assert partial.payment_status == "partial"
    assert over.payment_status == "overpaid"
    assert unpaid.payment_status == "unpaid"
    assert not_due.payment_status == "not_due"


def test_exempt_and_not_applicable_and_refund() -> None:
    exempt = assess_payment(
        eligible=True,
        expected_amount=10000,
        paid_amount=0,
        payment_count=0,
        exempt=True,
        obligation_confirmed=True,
        payment_year_confirmed=True,
    )
    na = assess_payment(
        eligible=False,
        expected_amount=None,
        paid_amount=0,
        payment_count=0,
    )
    refunded = assess_payment(
        eligible=True,
        expected_amount=10000,
        paid_amount=10000,
        payment_count=1,
        exempt=False,
        refunded_amount=10000,
        obligation_confirmed=True,
        payment_year_confirmed=True,
        due_date=date(2026, 1, 1),
        as_of=date(2026, 2, 1),
    )
    cancelled = assess_payment(
        eligible=True,
        expected_amount=10000,
        paid_amount=10000,
        payment_count=1,
        cancelled=True,
        obligation_confirmed=True,
        payment_year_confirmed=True,
    )
    assert exempt.payment_status == "exempt"
    assert na.payment_status == "not_applicable"
    assert refunded.payment_status == "unpaid"
    assert cancelled.payment_status == "needs_review"


def test_rates_unknown_denominator() -> None:
    assert collection_rate(100, None) is None
    assert household_payment_rate(1, 0) is None
