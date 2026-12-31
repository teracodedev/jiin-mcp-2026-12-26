"""納付状況の判定。入金記録の有無だけで未納とはしない。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from jiin_mcp.utils.money import to_decimal

PAYMENT_STATUSES = (
    "paid",
    "partial",
    "unpaid",
    "not_due",
    "overpaid",
    "exempt",
    "not_applicable",
    "no_payment_record",
    "unknown",
    "needs_review",
)


@dataclass(frozen=True)
class PaymentAssessment:
    payment_status: str
    expected_amount: Decimal | None
    paid_amount: Decimal | None
    outstanding_amount: Decimal | None
    overpaid_amount: Decimal | None
    assessment_basis: str
    reason: str | None
    data_completeness: str


def assess_payment(
    *,
    eligible: bool | None,
    expected_amount: object,
    paid_amount: object,
    payment_count: int,
    exempt: bool | None = None,
    due_date: date | None = None,
    as_of: date | None = None,
    cancelled: bool = False,
    refunded_amount: object = None,
    obligation_confirmed: bool = False,
    payment_year_confirmed: bool = False,
) -> PaymentAssessment:
    paid = to_decimal(paid_amount)
    if paid is None:
        paid = Decimal(0) if payment_count == 0 else None
    expected = to_decimal(expected_amount)
    refunded = to_decimal(refunded_amount) or Decimal(0)
    if paid is not None:
        paid = paid - refunded

    if cancelled:
        return PaymentAssessment(
            payment_status="needs_review",
            expected_amount=expected,
            paid_amount=paid,
            outstanding_amount=None,
            overpaid_amount=None,
            assessment_basis="insufficient_information",
            reason="取消または訂正の扱いを確認できないため判定できません。",
            data_completeness="unknown",
        )
    if eligible is False:
        return PaymentAssessment(
            payment_status="not_applicable",
            expected_amount=expected,
            paid_amount=paid,
            outstanding_amount=None,
            overpaid_amount=None,
            assessment_basis="confirmed",
            reason=None,
            data_completeness="complete",
        )
    if exempt is True:
        return PaymentAssessment(
            payment_status="exempt",
            expected_amount=expected,
            paid_amount=paid,
            outstanding_amount=Decimal(0) if expected is not None else None,
            overpaid_amount=None,
            assessment_basis="confirmed",
            reason=None,
            data_completeness="complete",
        )

    missing: list[str] = []
    if eligible is None:
        missing.append("納付対象未確認")
    if not obligation_confirmed or expected is None:
        missing.append("請求額不明")
    if not payment_year_confirmed:
        missing.append("納付対象年度不明")
    if exempt is None:
        missing.append("免除の有無が未確認")

    if missing:
        status = "no_payment_record" if payment_count == 0 else "needs_review"
        reason = (
            "入金記録はありませんが、納付義務と請求額が確認できないため未納とは判定できません。"
            if payment_count == 0
            else (
                "入金記録はありますが、納付義務と請求額が確認できないため"
                "完納・未納は判定できません。"
            )
        )
        return PaymentAssessment(
            payment_status=status,
            expected_amount=expected,
            paid_amount=paid if paid is not None else Decimal(0),
            outstanding_amount=None,
            overpaid_amount=None,
            assessment_basis="insufficient_information",
            reason=reason + "（" + "、".join(missing) + "）",
            data_completeness="unknown",
        )

    assert expected is not None
    assert paid is not None
    outstanding = expected - paid if paid < expected else Decimal(0)
    overpaid = paid - expected if paid > expected else Decimal(0)
    if due_date is not None and as_of is not None and as_of < due_date and paid < expected:
        status = "not_due"
    elif paid == 0:
        status = "unpaid"
    elif paid < expected:
        status = "partial"
    elif paid == expected:
        status = "paid"
    else:
        status = "overpaid"
    return PaymentAssessment(
        payment_status=status,
        expected_amount=expected,
        paid_amount=paid,
        outstanding_amount=outstanding,
        overpaid_amount=overpaid,
        assessment_basis="confirmed",
        reason=None,
        data_completeness="complete",
    )


def collection_rate(applied_amount: object, expected_total: object) -> Decimal | None:
    applied = to_decimal(applied_amount)
    expected = to_decimal(expected_total)
    if applied is None or expected is None or expected == 0:
        return None
    return (applied / expected) * Decimal(100)


def household_payment_rate(
    paid_households: int | None, eligible_households: int | None
) -> Decimal | None:
    if paid_households is None or eligible_households is None or eligible_households == 0:
        return None
    return (Decimal(paid_households) / Decimal(eligible_households)) * Decimal(100)
