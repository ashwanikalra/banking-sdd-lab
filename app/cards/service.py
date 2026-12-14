"""Debit-card business logic: listing, ownership checks, and block/unblock transitions."""

import logging
from collections.abc import Sequence

from sqlalchemy.orm import Session

from app.cards import repository
from app.cards.models import CardAction, CardStatus, DebitCard
from app.core.errors import DomainError
from app.customers import service as customer_service

logger = logging.getLogger(__name__)

# For each action: the status it applies to and the status it produces.
_TRANSITIONS: dict[CardAction, tuple[CardStatus, CardStatus]] = {
    CardAction.BLOCK: (CardStatus.ACTIVE, CardStatus.BLOCKED),
    CardAction.UNBLOCK: (CardStatus.BLOCKED, CardStatus.ACTIVE),
}


class CardNotFoundError(DomainError):
    status_code = 404
    code = "CARD_NOT_FOUND"
    message = "Card not found."


class InvalidCardStatusTransitionError(DomainError):
    status_code = 409
    code = "INVALID_CARD_STATUS_TRANSITION"
    message = "This action is not allowed for the card's current status."

    def __init__(self, current_status: CardStatus, action: CardAction) -> None:
        super().__init__([{"current_status": current_status.value, "action": action.value}])


def available_actions(status: CardStatus) -> list[CardAction]:
    return [action for action, (source, _) in _TRANSITIONS.items() if source == status]


def list_cards(db: Session, authenticated_id: str, customer_id: str) -> Sequence[DebitCard]:
    customer = customer_service.get_owned_customer(db, authenticated_id, customer_id)
    return repository.list_for_customer(db, customer.id)


def get_card(db: Session, authenticated_id: str, customer_id: str, card_id: str) -> DebitCard:
    customer = customer_service.get_owned_customer(db, authenticated_id, customer_id)
    card = repository.get_for_customer(db, customer.id, card_id)
    if card is None:
        raise CardNotFoundError()
    return card


def set_status_if_current(
    db: Session, card: DebitCard, expected: CardStatus, new: CardStatus
) -> bool:
    """Set the status only if the stored one is still ``expected``. Returns whether it was.

    Does not commit: the caller owns the transaction and must have checked ownership.
    """
    return repository.update_status_if_current(db, card.id, expected, new)


def change_status(
    db: Session, authenticated_id: str, customer_id: str, card_id: str, action: CardAction
) -> DebitCard:
    """Apply a block or unblock action.

    Repeating an action whose target status is already set returns the card
    unchanged (idempotent). Any other disallowed transition raises a conflict.
    """
    card = get_card(db, authenticated_id, customer_id, card_id)
    source, target = _TRANSITIONS[action]

    if card.status == target:
        return card
    if card.status != source:
        raise InvalidCardStatusTransitionError(card.status, action)

    # Conditional update so a concurrent change between read and write cannot
    # produce a transition the rules do not allow.
    if not repository.update_status_if_current(db, card.id, source, target):
        db.rollback()
        db.refresh(card)
        if card.status == target:
            return card
        raise InvalidCardStatusTransitionError(card.status, action)

    db.commit()
    db.refresh(card)
    logger.info(
        "Card status changed: customer_id=%s card_id=%s from=%s to=%s",
        customer_id,
        card.public_id,
        source.value,
        target.value,
    )
    return card
