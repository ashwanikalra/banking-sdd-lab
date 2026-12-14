"""Debit-card replacement business logic. One function decides eligibility for every use."""

import logging
import secrets
import string
from dataclasses import dataclass
from datetime import UTC, date, datetime
from enum import StrEnum

from pydantic import TypeAdapter
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cards import service as card_service
from app.cards.models import CardStatus, DebitCard
from app.core import clock
from app.core.errors import DomainError
from app.customers import service as customer_service
from app.customers.models import MailingAddress
from app.replacements import repository
from app.replacements.models import (
    ReplacementReason,
    ReplacementRequest,
    ReplacementRequestStatus,
)

logger = logging.getLogger(__name__)

_REPLACEABLE_STATUSES = (CardStatus.ACTIVE, CardStatus.BLOCKED)
_DELIVERY_COUNTRY = "Canada"

# The fee depends only on the reason (BR-013, BR-014).
FEE_CENTS = {
    ReplacementReason.LOST: 1000,
    ReplacementReason.STOLEN: 0,
    ReplacementReason.DAMAGED: 500,
}
FEE_CURRENCY = "CAD"

# An estimate, not a guarantee (BR-010).
DELIVERY_MIN_BUSINESS_DAYS = 5
DELIVERY_MAX_BUSINESS_DAYS = 7

_REFERENCE_CHARACTERS = string.ascii_uppercase + string.digits
_MAX_SUBMISSION_ATTEMPTS = 5


class UnavailableCause(StrEnum):
    ALREADY_REQUESTED = "ALREADY_REQUESTED"
    CARD_STATUS = "CARD_STATUS"
    CARD_EXPIRED = "CARD_EXPIRED"
    NO_ELIGIBLE_ADDRESS = "NO_ELIGIBLE_ADDRESS"


class CardEffect(StrEnum):
    """What happens to the existing card, and when."""

    DISABLED_AT_SUBMISSION = "DISABLED_AT_SUBMISSION"
    DEACTIVATED_ON_REPLACEMENT_ACTIVATION = "DEACTIVATED_ON_REPLACEMENT_ACTIVATION"


CARD_EFFECTS = {
    ReplacementReason.LOST: CardEffect.DISABLED_AT_SUBMISSION,
    ReplacementReason.STOLEN: CardEffect.DISABLED_AT_SUBMISSION,
    ReplacementReason.DAMAGED: CardEffect.DEACTIVATED_ON_REPLACEMENT_ACTIVATION,
}


class ReplacementAlreadyRequestedError(DomainError):
    status_code = 409
    code = "REPLACEMENT_ALREADY_REQUESTED"
    message = "A replacement has already been requested for this card."

    def __init__(self, request: ReplacementRequest) -> None:
        # Pydantic formats the time, so that it looks the same as in the response models.
        submitted_at = TypeAdapter(datetime).dump_python(submitted_at_utc(request), mode="json")
        super().__init__([{"reference": request.reference, "submitted_at": submitted_at}])


class CardNotEligibleForReplacementError(DomainError):
    status_code = 409
    code = "CARD_NOT_ELIGIBLE_FOR_REPLACEMENT"
    message = "This card is not eligible for replacement."


class NoEligibleAddressError(DomainError):
    status_code = 409
    code = "NO_ELIGIBLE_ADDRESS"
    message = (
        "We don't have a registered Canadian mailing address for you. "
        "Please update your address through the bank's address-update process."
    )


@dataclass(frozen=True)
class Eligibility:
    """Whether a card can be replaced now. ``mailing_address`` is set only if it can."""

    card: DebitCard
    unavailable_cause: UnavailableCause | None = None
    active_request: ReplacementRequest | None = None
    mailing_address: MailingAddress | None = None


@dataclass(frozen=True)
class Submission:
    """A recorded request, held in memory so that nothing is read after the commit."""

    reference: str
    status: ReplacementRequestStatus
    reason: ReplacementReason
    submitted_at: datetime
    fee_cents: int
    fee_currency: str
    card_status: CardStatus


def submitted_at_utc(request: ReplacementRequest) -> datetime:
    return request.submitted_at.replace(tzinfo=UTC)


def _is_expired(card: DebitCard, today: date) -> bool:
    """A card is valid through the last day of its expiry month."""
    return (card.expiry_year, card.expiry_month) < (today.year, today.month)


def get_eligibility(
    db: Session, authenticated_id: str, customer_id: str, card_id: str
) -> Eligibility:
    """Evaluate an own card. If several causes apply, the first one checked is given."""
    card = card_service.get_card(db, authenticated_id, customer_id, card_id)

    active_request = repository.get_active_for_card(db, card.id)
    if active_request is not None:
        return Eligibility(card, UnavailableCause.ALREADY_REQUESTED, active_request)
    if card.status not in _REPLACEABLE_STATUSES:
        return Eligibility(card, UnavailableCause.CARD_STATUS)
    if _is_expired(card, clock.utc_now().date()):
        return Eligibility(card, UnavailableCause.CARD_EXPIRED)

    address = customer_service.get_owned_mailing_address(db, authenticated_id, customer_id)
    if address is None or address.country != _DELIVERY_COUNTRY:
        return Eligibility(card, UnavailableCause.NO_ELIGIBLE_ADDRESS)
    return Eligibility(card, mailing_address=address)


def require_eligible(
    db: Session, authenticated_id: str, customer_id: str, card_id: str
) -> Eligibility:
    """Return the evaluation of an eligible card, or raise the error for its cause."""
    eligibility = get_eligibility(db, authenticated_id, customer_id, card_id)
    match eligibility.unavailable_cause:
        case UnavailableCause.ALREADY_REQUESTED:
            raise ReplacementAlreadyRequestedError(eligibility.active_request)
        case UnavailableCause.CARD_STATUS as cause:
            raise CardNotEligibleForReplacementError(
                [{"cause": cause.value, "current_status": eligibility.card.status.value}]
            )
        case UnavailableCause.CARD_EXPIRED as cause:
            raise CardNotEligibleForReplacementError([{"cause": cause.value}])
        case UnavailableCause.NO_ELIGIBLE_ADDRESS:
            raise NoEligibleAddressError()
    return eligibility


def _generate_reference() -> str:
    return "RPL-" + "".join(secrets.choice(_REFERENCE_CHARACTERS) for _ in range(8))


def submit_request(
    db: Session,
    authenticated_id: str,
    customer_id: str,
    card_id: str,
    reason: ReplacementReason,
) -> Submission:
    """Record a replacement request and its effect on the card in one transaction.

    An attempt that conflicts with a concurrent change is rolled back, and the next one
    evaluates eligibility again, so the outcome reflects the new state.
    """
    for _attempt in range(_MAX_SUBMISSION_ATTEMPTS):
        submission = _try_submit(db, authenticated_id, customer_id, card_id, reason)
        if submission is not None:
            return submission
    raise RuntimeError("The replacement request could not be recorded after repeated conflicts.")


def _try_submit(
    db: Session,
    authenticated_id: str,
    customer_id: str,
    card_id: str,
    reason: ReplacementReason,
) -> Submission | None:
    """Make one attempt. Returns None, with nothing recorded, if something conflicts."""
    card = require_eligible(db, authenticated_id, customer_id, card_id).card
    status_before = card.status
    disabled_now = CARD_EFFECTS[reason] == CardEffect.DISABLED_AT_SUBMISSION
    submission = Submission(
        reference=_generate_reference(),
        status=ReplacementRequestStatus.SUBMITTED,
        reason=reason,
        submitted_at=clock.utc_now(),
        fee_cents=FEE_CENTS[reason],
        fee_currency=FEE_CURRENCY,
        card_status=CardStatus.REPLACED if disabled_now else status_before,
    )
    request = ReplacementRequest(
        reference=submission.reference,
        customer_id=card.customer_id,
        card_id=card.id,
        reason=submission.reason,
        status=submission.status,
        fee_cents=submission.fee_cents,
        fee_currency=submission.fee_currency,
        card_status_before=status_before,
        card_status_after=submission.card_status,
        submitted_at=submission.submitted_at.replace(tzinfo=None),
    )
    try:
        repository.add(db, request)
    except IntegrityError:
        # Another active request for the card, or a reference that is already in use.
        db.rollback()
        return None
    # For a damaged card the status does not change, but this proves that it is still current.
    if not card_service.set_status_if_current(db, card, status_before, submission.card_status):
        db.rollback()
        return None

    db.commit()
    logger.info(
        "Replacement requested: reference=%s customer_id=%s card_id=%s reason=%s from=%s to=%s",
        submission.reference,
        customer_id,
        card_id,
        reason.value,
        status_before.value,
        submission.card_status.value,
    )
    return submission
