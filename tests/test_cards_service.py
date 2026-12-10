"""Unit tests for the card and customer services (business rules in spec section 3)."""

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.cards import repository, service
from app.cards.models import CardAction, CardStatus, DebitCard
from app.core.errors import NotAuthenticatedError
from app.customers import service as customer_service
from app.customers.service import CustomerNotFoundError
from tests.conftest import (
    JORDAN_ACTIVE_CARD,
    JORDAN_BLOCKED_CARD,
    JORDAN_ID,
    JORDAN_INACTIVE_CARD,
    SAM_CARD,
    SAM_ID,
    UNKNOWN_ID,
)


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (CardStatus.ACTIVE, [CardAction.BLOCK]),
        (CardStatus.BLOCKED, [CardAction.UNBLOCK]),
        (CardStatus.INACTIVE, []),
    ],
)
def test_available_actions_per_status(status: CardStatus, expected: list[CardAction]) -> None:
    assert service.available_actions(status) == expected


@pytest.mark.parametrize(
    ("card_id", "action", "expected"),
    [
        (JORDAN_ACTIVE_CARD, CardAction.BLOCK, CardStatus.BLOCKED),
        (JORDAN_BLOCKED_CARD, CardAction.UNBLOCK, CardStatus.ACTIVE),
        (JORDAN_BLOCKED_CARD, CardAction.BLOCK, CardStatus.BLOCKED),
        (JORDAN_ACTIVE_CARD, CardAction.UNBLOCK, CardStatus.ACTIVE),
    ],
)
def test_change_status_allowed_and_idempotent(
    db: Session, card_id: str, action: CardAction, expected: CardStatus
) -> None:
    card = service.change_status(db, JORDAN_ID, JORDAN_ID, card_id, action)
    assert card.status == expected


@pytest.mark.parametrize("action", list(CardAction))
def test_change_status_on_inactive_card_raises_conflict(db: Session, action: CardAction) -> None:
    with pytest.raises(service.InvalidCardStatusTransitionError) as exc_info:
        service.change_status(db, JORDAN_ID, JORDAN_ID, JORDAN_INACTIVE_CARD, action)
    assert exc_info.value.details == [{"current_status": "INACTIVE", "action": action.value}]
    db.expire_all()
    assert service.get_card(db, JORDAN_ID, JORDAN_ID, JORDAN_INACTIVE_CARD).status == (
        CardStatus.INACTIVE
    )


def test_get_card_rejects_other_customers_card(db: Session) -> None:
    with pytest.raises(service.CardNotFoundError):
        service.get_card(db, JORDAN_ID, JORDAN_ID, SAM_CARD)


def test_list_cards_rejects_other_customer_path(db: Session) -> None:
    with pytest.raises(CustomerNotFoundError):
        service.list_cards(db, JORDAN_ID, SAM_ID)


def test_change_status_rejects_other_customers_card(db: Session) -> None:
    with pytest.raises(service.CardNotFoundError):
        service.change_status(db, JORDAN_ID, JORDAN_ID, SAM_CARD, CardAction.BLOCK)


def test_unknown_authenticated_identity_raises_not_authenticated(db: Session) -> None:
    with pytest.raises(NotAuthenticatedError):
        customer_service.get_authenticated_customer(db, UNKNOWN_ID)


def test_conditional_update_conflict_is_reevaluated(db: Session, monkeypatch) -> None:
    """If the card changes between read and write, the result reflects the new status."""

    def concurrent_block_then_fail(session, card_id, expected, new):
        # Simulate another request blocking the card just before this update runs.
        session.execute(
            update(DebitCard).where(DebitCard.id == card_id).values(status=CardStatus.BLOCKED)
        )
        session.commit()
        return False

    monkeypatch.setattr(repository, "update_status_if_current", concurrent_block_then_fail)
    card = service.change_status(db, JORDAN_ID, JORDAN_ID, JORDAN_ACTIVE_CARD, CardAction.BLOCK)
    assert card.status == CardStatus.BLOCKED
