"""Unit tests for the services that support debit-card replacement (spec LB-CR-001)."""

import re
from datetime import UTC, datetime
from threading import Barrier, Thread

import pytest
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cards import service as card_service
from app.cards.models import CardStatus, DebitCard
from app.cards.service import CardNotFoundError
from app.core import clock
from app.core.errors import DomainError, NotAuthenticatedError
from app.customers import service as customer_service
from app.customers.models import MailingAddress
from app.customers.service import CustomerNotFoundError
from app.replacements import service
from app.replacements.models import (
    ReplacementReason,
    ReplacementRequest,
    ReplacementRequestStatus,
)
from app.replacements.service import UnavailableCause
from tests.conftest import (
    JORDAN_ACTIVE_CARD,
    JORDAN_BLOCKED_CARD,
    JORDAN_ID,
    JORDAN_INACTIVE_CARD,
    SAM_CARD,
    SAM_ID,
    UNKNOWN_ID,
)

NOW = datetime(2026, 12, 13, 15, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch) -> None:
    set_time(monkeypatch, NOW)


def set_time(monkeypatch, now: datetime) -> None:
    monkeypatch.setattr(clock, "utc_now", lambda: now)


def set_card(db: Session, public_id: str, **values) -> None:
    db.execute(update(DebitCard).where(DebitCard.public_id == public_id).values(**values))
    db.commit()


def make_address_ineligible(db: Session, kind: str) -> None:
    """Leave every customer without an eligible address: "missing" or "foreign"."""
    if kind == "missing":
        db.execute(delete(MailingAddress))
    else:
        db.execute(update(MailingAddress).values(country="Examplestan"))
    db.commit()


def stored_request(db: Session, card_public_id: str, reference: str, **values) -> None:
    """Store a request directly, without the rules that the service applies."""
    card = db.scalars(select(DebitCard).where(DebitCard.public_id == card_public_id)).one()
    fields = {
        "reference": reference,
        "customer_id": card.customer_id,
        "card_id": card.id,
        "reason": ReplacementReason.DAMAGED,
        "status": ReplacementRequestStatus.SUBMITTED,
        "fee_cents": 500,
        "fee_currency": "CAD",
        "card_status_before": CardStatus.ACTIVE,
        "card_status_after": CardStatus.ACTIVE,
        "submitted_at": datetime(2026, 12, 1, 9, 0),
    }
    db.add(ReplacementRequest(**(fields | values)))
    db.commit()


def jordan_eligibility(db: Session, card_id: str = JORDAN_ACTIVE_CARD) -> service.Eligibility:
    return service.get_eligibility(db, JORDAN_ID, JORDAN_ID, card_id)


@pytest.mark.parametrize(
    ("customer_id", "line1", "line2"),
    [(JORDAN_ID, "12 Harbour Lane", "Apt 4B"), (SAM_ID, "48 Orchard Road", None)],
)
def test_lbcr001_customer_gets_their_own_mailing_address(
    db: Session, customer_id: str, line1: str, line2: str | None
) -> None:
    address = customer_service.get_owned_mailing_address(db, customer_id, customer_id)
    assert (address.line1, address.line2) == (line1, line2)


def test_lbcr001_ac49_customer_without_an_address_gets_none(db: Session) -> None:
    jordan = customer_service.get_owned_customer(db, JORDAN_ID, JORDAN_ID)
    db.execute(delete(MailingAddress).where(MailingAddress.customer_id == jordan.id))
    db.commit()

    assert customer_service.get_owned_mailing_address(db, JORDAN_ID, JORDAN_ID) is None
    assert customer_service.get_owned_mailing_address(db, SAM_ID, SAM_ID) is not None


@pytest.mark.parametrize("customer_id", [SAM_ID, UNKNOWN_ID])
def test_lbcr001_another_customers_address_is_refused(db: Session, customer_id: str) -> None:
    with pytest.raises(CustomerNotFoundError):
        customer_service.get_owned_mailing_address(db, JORDAN_ID, customer_id)


def test_lbcr001_address_requires_a_known_identity(db: Session) -> None:
    with pytest.raises(NotAuthenticatedError):
        customer_service.get_owned_mailing_address(db, UNKNOWN_ID, UNKNOWN_ID)


def test_lbcr001_second_address_is_rejected_without_exposing_it(db: Session) -> None:
    """A customer has at most one address, and database errors, which are logged, omit values."""
    jordan = customer_service.get_owned_customer(db, JORDAN_ID, JORDAN_ID)
    db.add(
        MailingAddress(
            customer_id=jordan.id,
            line1="9 Sample Street",
            city="Lumenville",
            province="ON",
            postal_code="Z9Z 9Z9",
            country="Canada",
        )
    )
    with pytest.raises(IntegrityError) as exc_info:
        db.commit()
    assert "mailing_addresses.customer_id" in str(exc_info.value)
    assert "Sample Street" not in str(exc_info.value)
    assert "Z9Z" not in str(exc_info.value)


# --- Eligibility --------------------------------------------------------------


@pytest.mark.parametrize("card_id", [JORDAN_ACTIVE_CARD, JORDAN_BLOCKED_CARD])
def test_lbcr001_ac8_active_and_blocked_cards_are_eligible(db: Session, card_id: str) -> None:
    eligibility = jordan_eligibility(db, card_id)
    assert eligibility.unavailable_cause is None
    assert eligibility.active_request is None
    assert eligibility.mailing_address.line1 == "12 Harbour Lane"


@pytest.mark.parametrize("status", [CardStatus.INACTIVE, CardStatus.REPLACED])
def test_lbcr001_ac8_other_statuses_are_not_eligible(db: Session, status: CardStatus) -> None:
    set_card(db, JORDAN_ACTIVE_CARD, status=status)
    assert jordan_eligibility(db).unavailable_cause == UnavailableCause.CARD_STATUS


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2029, 7, 31, 12, 0, tzinfo=UTC), None),
        (datetime(2029, 8, 31, 23, 59, 59, tzinfo=UTC), None),
        (datetime(2029, 9, 1, 0, 0, tzinfo=UTC), UnavailableCause.CARD_EXPIRED),
        (datetime(2030, 1, 1, 0, 0, tzinfo=UTC), UnavailableCause.CARD_EXPIRED),
    ],
)
def test_lbcr001_ac7_card_is_valid_through_the_last_day_of_its_expiry_month(
    db: Session, monkeypatch, now: datetime, expected: UnavailableCause | None
) -> None:
    # The card expires 08/2029.
    set_time(monkeypatch, now)
    assert jordan_eligibility(db).unavailable_cause == expected


@pytest.mark.parametrize("address", ["missing", "foreign"])
def test_lbcr001_ac48_first_cause_in_order_is_given(db: Session, address: str) -> None:
    """Start with every cause at once, and remove the first one each time."""
    make_address_ineligible(db, address)
    set_card(db, JORDAN_ACTIVE_CARD, status=CardStatus.REPLACED, expiry_month=11, expiry_year=2026)
    stored_request(db, JORDAN_ACTIVE_CARD, "RPL-AAAA1111")

    eligibility = jordan_eligibility(db)
    assert eligibility.unavailable_cause == UnavailableCause.ALREADY_REQUESTED
    assert eligibility.active_request.reference == "RPL-AAAA1111"
    assert eligibility.mailing_address is None

    db.execute(delete(ReplacementRequest))
    db.commit()
    eligibility = jordan_eligibility(db)
    assert eligibility.unavailable_cause == UnavailableCause.CARD_STATUS
    assert eligibility.active_request is None
    assert eligibility.mailing_address is None

    set_card(db, JORDAN_ACTIVE_CARD, status=CardStatus.ACTIVE)
    eligibility = jordan_eligibility(db)
    assert eligibility.unavailable_cause == UnavailableCause.CARD_EXPIRED
    assert eligibility.mailing_address is None

    set_card(db, JORDAN_ACTIVE_CARD, expiry_month=12)
    eligibility = jordan_eligibility(db)
    assert eligibility.unavailable_cause == UnavailableCause.NO_ELIGIBLE_ADDRESS
    assert eligibility.mailing_address is None


def test_lbcr001_ac9_active_request_belongs_to_the_card(db: Session) -> None:
    stored_request(db, JORDAN_ACTIVE_CARD, "RPL-AAAA1111")
    assert jordan_eligibility(db, JORDAN_ACTIVE_CARD).active_request is not None
    assert jordan_eligibility(db, JORDAN_BLOCKED_CARD).active_request is None


def test_lbcr001_eligibility_checks_ownership(db: Session) -> None:
    with pytest.raises(NotAuthenticatedError):
        service.get_eligibility(db, UNKNOWN_ID, UNKNOWN_ID, JORDAN_ACTIVE_CARD)
    with pytest.raises(CustomerNotFoundError):
        service.get_eligibility(db, JORDAN_ID, SAM_ID, SAM_CARD)
    with pytest.raises(CardNotFoundError):
        service.get_eligibility(db, JORDAN_ID, JORDAN_ID, SAM_CARD)


# --- Stored requests ----------------------------------------------------------


def test_lbcr001_second_active_request_for_a_card_is_rejected(db: Session) -> None:
    stored_request(db, JORDAN_ACTIVE_CARD, "RPL-AAAA1111")
    stored_request(db, JORDAN_BLOCKED_CARD, "RPL-BBBB2222")
    with pytest.raises(IntegrityError, match="replacement_requests.card_id"):
        stored_request(db, JORDAN_ACTIVE_CARD, "RPL-CCCC3333")


def test_lbcr001_duplicate_reference_is_rejected(db: Session) -> None:
    stored_request(db, JORDAN_ACTIVE_CARD, "RPL-AAAA1111")
    with pytest.raises(IntegrityError, match="replacement_requests.reference"):
        stored_request(db, JORDAN_BLOCKED_CARD, "RPL-AAAA1111")


@pytest.mark.parametrize(
    ("column", "value", "constraint"),
    [
        ("reason", "EXPIRED", "ck_replacement_requests_reason"),
        ("status", "CANCELLED", "ck_replacement_requests_status"),
        ("fee_cents", -1, "ck_replacement_requests_fee_cents"),
        ("card_status_before", "LOST", "ck_replacement_requests_card_status_before"),
        ("card_status_after", "LOST", "ck_replacement_requests_card_status_after"),
    ],
)
def test_lbcr001_invalid_request_values_are_rejected(
    db: Session, column: str, value: str | int, constraint: str
) -> None:
    stored_request(db, JORDAN_INACTIVE_CARD, "RPL-AAAA1111")
    with pytest.raises(IntegrityError, match=constraint):
        db.connection().exec_driver_sql(f"UPDATE replacement_requests SET {column} = ?", (value,))


# --- Options ------------------------------------------------------------------


def test_lbcr001_ac48_refusals_follow_the_same_order_as_eligibility(db: Session) -> None:
    make_address_ineligible(db, "missing")
    set_card(db, JORDAN_ACTIVE_CARD, status=CardStatus.REPLACED, expiry_month=11, expiry_year=2026)
    stored_request(db, JORDAN_ACTIVE_CARD, "RPL-AAAA1111")

    def refusal() -> tuple[type, list]:
        with pytest.raises(DomainError) as exc_info:
            service.require_eligible(db, JORDAN_ID, JORDAN_ID, JORDAN_ACTIVE_CARD)
        return type(exc_info.value), exc_info.value.details

    assert refusal() == (
        service.ReplacementAlreadyRequestedError,
        [{"reference": "RPL-AAAA1111", "submitted_at": "2026-12-01T09:00:00Z"}],
    )
    db.execute(delete(ReplacementRequest))
    db.commit()
    assert refusal() == (
        service.CardNotEligibleForReplacementError,
        [{"cause": "CARD_STATUS", "current_status": "REPLACED"}],
    )
    set_card(db, JORDAN_ACTIVE_CARD, status=CardStatus.ACTIVE)
    assert refusal() == (
        service.CardNotEligibleForReplacementError,
        [{"cause": "CARD_EXPIRED"}],
    )
    set_card(db, JORDAN_ACTIVE_CARD, expiry_month=12)
    assert refusal() == (service.NoEligibleAddressError, [])


def test_lbcr001_ac4_fee_and_card_effect_for_each_reason() -> None:
    assert service.FEE_CENTS == {"LOST": 1000, "STOLEN": 0, "DAMAGED": 500}
    assert service.FEE_CURRENCY == "CAD"
    assert service.CARD_EFFECTS == {
        "LOST": "DISABLED_AT_SUBMISSION",
        "STOLEN": "DISABLED_AT_SUBMISSION",
        "DAMAGED": "DEACTIVATED_ON_REPLACEMENT_ACTIVATION",
    }


# --- Submission ---------------------------------------------------------------


def submit(
    db: Session, reason: ReplacementReason, card_id: str = JORDAN_ACTIVE_CARD
) -> service.Submission:
    return service.submit_request(db, JORDAN_ID, JORDAN_ID, card_id, reason)


def request_count(db: Session) -> int:
    db.rollback()
    return db.scalar(select(func.count()).select_from(ReplacementRequest))


def card_status(db: Session, card_id: str = JORDAN_ACTIVE_CARD) -> CardStatus:
    db.rollback()
    return db.scalars(select(DebitCard.status).where(DebitCard.public_id == card_id)).one()


def test_lbcr001_ac10_ac15_generated_references() -> None:
    references = {service._generate_reference() for _ in range(1000)}
    assert len(references) == 1000
    assert all(re.fullmatch(r"RPL-[A-Z0-9]{8}", reference) for reference in references)


@pytest.mark.parametrize("before", [CardStatus.ACTIVE, CardStatus.BLOCKED])
@pytest.mark.parametrize("reason", list(ReplacementReason))
def test_lbcr001_ac13_request_record(
    db: Session, reason: ReplacementReason, before: CardStatus
) -> None:
    set_card(db, JORDAN_ACTIVE_CARD, status=before)
    after = before if reason == ReplacementReason.DAMAGED else CardStatus.REPLACED

    submission = submit(db, reason)

    assert card_status(db) == after
    request = db.scalars(select(ReplacementRequest)).one()
    card = db.scalars(select(DebitCard).where(DebitCard.public_id == JORDAN_ACTIVE_CARD)).one()
    assert request.reference == submission.reference
    assert (request.customer_id, request.card_id) == (card.customer_id, card.id)
    assert (request.reason, request.status) == (reason, ReplacementRequestStatus.SUBMITTED)
    assert (request.card_status_before, request.card_status_after) == (before, after)
    assert service.submitted_at_utc(request) == submission.submitted_at == NOW
    expected_cents = {"LOST": 1000, "STOLEN": 0, "DAMAGED": 500}[reason]
    assert (request.fee_cents, request.fee_currency) == (expected_cents, "CAD")


def test_lbcr001_ac15_reference_collision_gets_a_new_reference(db: Session, monkeypatch) -> None:
    stored_request(db, JORDAN_BLOCKED_CARD, "RPL-AAAA1111")
    references = iter(["RPL-AAAA1111", "RPL-BBBB2222"])
    monkeypatch.setattr(service, "_generate_reference", lambda: next(references))

    assert submit(db, ReplacementReason.LOST).reference == "RPL-BBBB2222"
    assert request_count(db) == 2
    assert card_status(db) == CardStatus.REPLACED


def test_lbcr001_submission_gives_up_after_repeated_conflicts(db: Session, monkeypatch) -> None:
    stored_request(db, JORDAN_BLOCKED_CARD, "RPL-AAAA1111")
    attempts = []

    def colliding_reference() -> str:
        attempts.append(None)
        return "RPL-AAAA1111"

    monkeypatch.setattr(service, "_generate_reference", colliding_reference)
    with pytest.raises(RuntimeError, match="repeated conflicts"):
        submit(db, ReplacementReason.LOST)
    assert len(attempts) == 5
    assert request_count(db) == 1
    assert card_status(db) == CardStatus.ACTIVE


def run_after_first_eligibility_check(monkeypatch, change) -> None:
    """Run ``change`` once, between the eligibility check and the insert."""
    generate = service._generate_reference
    pending = [change]

    def generate_after_change() -> str:
        if pending:
            pending.pop()()
        return generate()

    monkeypatch.setattr(service, "_generate_reference", generate_after_change)


@pytest.mark.parametrize("reason", [ReplacementReason.LOST, ReplacementReason.DAMAGED])
def test_lbcr001_ac19_competing_request_is_reported_as_already_requested(
    db: Session, engine: Engine, monkeypatch, reason: ReplacementReason
) -> None:
    def competing_request() -> None:
        with Session(engine) as other:
            stored_request(other, JORDAN_ACTIVE_CARD, "RPL-AAAA1111")

    run_after_first_eligibility_check(monkeypatch, competing_request)
    with pytest.raises(service.ReplacementAlreadyRequestedError) as exc_info:
        submit(db, reason)
    assert exc_info.value.details[0]["reference"] == "RPL-AAAA1111"
    assert request_count(db) == 1
    assert card_status(db) == CardStatus.ACTIVE


@pytest.mark.parametrize(
    ("reason", "after"),
    [
        (ReplacementReason.LOST, CardStatus.REPLACED),
        (ReplacementReason.DAMAGED, CardStatus.BLOCKED),
    ],
)
def test_lbcr001_concurrent_block_is_picked_up(
    db: Session, engine: Engine, monkeypatch, reason: ReplacementReason, after: CardStatus
) -> None:
    def block() -> None:
        with Session(engine) as other:
            set_card(other, JORDAN_ACTIVE_CARD, status=CardStatus.BLOCKED)

    run_after_first_eligibility_check(monkeypatch, block)
    assert submit(db, reason).card_status == after

    assert card_status(db) == after
    request = db.scalars(select(ReplacementRequest)).one()
    assert (request.card_status_before, request.card_status_after) == (CardStatus.BLOCKED, after)


def test_lbcr001_concurrent_change_to_an_ineligible_status_is_refused(
    db: Session, engine: Engine, monkeypatch
) -> None:
    def deactivate() -> None:
        with Session(engine) as other:
            set_card(other, JORDAN_ACTIVE_CARD, status=CardStatus.INACTIVE)

    run_after_first_eligibility_check(monkeypatch, deactivate)
    with pytest.raises(service.CardNotEligibleForReplacementError):
        submit(db, ReplacementReason.LOST)
    assert request_count(db) == 0
    assert card_status(db) == CardStatus.INACTIVE


@pytest.mark.parametrize("reason", [ReplacementReason.LOST, ReplacementReason.DAMAGED])
def test_lbcr001_ac19_simultaneous_submissions_record_one_request(
    db: Session, engine: Engine, monkeypatch, reason: ReplacementReason
) -> None:
    """Both threads pass the eligibility check before either one inserts."""
    barrier = Barrier(2, timeout=10)
    generate = service._generate_reference

    def generate_together() -> str:
        barrier.wait()
        return generate()

    monkeypatch.setattr(service, "_generate_reference", generate_together)
    outcomes: list[service.Submission | Exception] = []

    def run() -> None:
        with Session(engine) as session:
            try:
                outcomes.append(submit(session, reason))
            except Exception as error:  # Reported by the assertions below.
                outcomes.append(error)

    threads = [Thread(target=run) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    accepted = [o for o in outcomes if isinstance(o, service.Submission)]
    refused = [o for o in outcomes if isinstance(o, service.ReplacementAlreadyRequestedError)]
    assert (len(accepted), len(refused)) == (1, 1), outcomes
    assert refused[0].details[0]["reference"] == accepted[0].reference
    assert request_count(db) == 1
    assert card_status(db) == accepted[0].card_status


def test_lbcr001_ac44_unexpected_failure_records_nothing(db: Session, monkeypatch) -> None:
    def fail(*_args) -> bool:
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(card_service, "set_status_if_current", fail)
    with pytest.raises(RuntimeError, match="simulated failure"):
        submit(db, ReplacementReason.LOST)
    assert request_count(db) == 0
    assert card_status(db) == CardStatus.ACTIVE


def test_lbcr001_submission_checks_ownership(db: Session) -> None:
    reason = ReplacementReason.LOST
    with pytest.raises(NotAuthenticatedError):
        service.submit_request(db, UNKNOWN_ID, UNKNOWN_ID, JORDAN_ACTIVE_CARD, reason)
    with pytest.raises(CustomerNotFoundError):
        service.submit_request(db, JORDAN_ID, SAM_ID, SAM_CARD, reason)
    with pytest.raises(CardNotFoundError):
        service.submit_request(db, JORDAN_ID, JORDAN_ID, SAM_CARD, reason)
    assert request_count(db) == 0
    assert card_status(db, SAM_CARD) == CardStatus.ACTIVE
