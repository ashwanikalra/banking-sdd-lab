"""API tests for debit-card replacement (spec LB-CR-001)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.cards.models import CardStatus, DebitCard
from app.customers.models import MailingAddress
from tests.conftest import JORDAN_ACTIVE_CARD, JORDAN_ID, assert_error

CARDS = f"/api/v1/customers/{JORDAN_ID}/cards"


def set_status(db: Session, public_id: str, status: CardStatus) -> None:
    db.execute(update(DebitCard).where(DebitCard.public_id == public_id).values(status=status))
    db.commit()


def stored_status(db: Session, public_id: str) -> CardStatus:
    db.expire_all()
    return db.scalars(select(DebitCard.status).where(DebitCard.public_id == public_id)).one()


@pytest.mark.parametrize("action", ["block", "unblock"])
def test_lbcr001_ac25_block_and_unblock_are_refused_for_a_replaced_card(
    client: TestClient, db: Session, action: str
) -> None:
    set_status(db, JORDAN_ACTIVE_CARD, CardStatus.REPLACED)

    response = client.post(f"{CARDS}/{JORDAN_ACTIVE_CARD}/{action}")

    error = assert_error(response, 409, "INVALID_CARD_STATUS_TRANSITION")
    assert error["details"] == [{"current_status": "REPLACED", "action": action.upper()}]
    assert stored_status(db, JORDAN_ACTIVE_CARD) == CardStatus.REPLACED


def test_lbcr001_replaced_card_is_readable_and_offers_no_actions(
    client: TestClient, db: Session
) -> None:
    set_status(db, JORDAN_ACTIVE_CARD, CardStatus.REPLACED)

    details = client.get(f"{CARDS}/{JORDAN_ACTIVE_CARD}")

    assert details.status_code == 200
    assert details.json()["status"] == "REPLACED"
    assert details.json()["available_actions"] == []
    assert client.get(CARDS).json()["cards"][0] == details.json()


def test_lbcr001_ac32_profile_does_not_contain_the_address(client: TestClient, db: Session) -> None:
    assert db.scalar(select(func.count()).select_from(MailingAddress)) == 2

    for path in ("/api/v1/customers/me", f"/api/v1/customers/{JORDAN_ID}"):
        response = client.get(path)
        assert response.status_code == 200
        assert set(response.json()) == {"customer_id", "full_name", "email", "customer_since"}
        assert "Harbour" not in response.text


def test_lbcr001_ac49_portal_works_for_a_customer_without_an_address(
    client: TestClient, db: Session
) -> None:
    card = f"{CARDS}/{JORDAN_ACTIVE_CARD}"
    reads = ("/api/v1/customers/me", f"/api/v1/customers/{JORDAN_ID}", CARDS, card)
    with_address = [client.get(path).json() for path in reads]
    db.execute(delete(MailingAddress))
    db.commit()

    responses = [client.get(path) for path in reads]
    assert [response.status_code for response in responses] == [200] * len(reads)
    assert [response.json() for response in responses] == with_address

    blocked = client.post(f"{card}/block")
    assert (blocked.status_code, blocked.json()["status"]) == (200, "BLOCKED")
    unblocked = client.post(f"{card}/unblock")
    assert (unblocked.status_code, unblocked.json()["status"]) == (200, "ACTIVE")
