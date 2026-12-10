"""API tests for debit-card endpoints (spec AC-6 to AC-17)."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cards.models import CardStatus, DebitCard
from tests.conftest import (
    JORDAN_ACTIVE_CARD,
    JORDAN_BLOCKED_CARD,
    JORDAN_ID,
    JORDAN_INACTIVE_CARD,
    SAM_CARD,
    SAM_ID,
    UNKNOWN_ID,
    assert_error,
)

CARDS = f"/api/v1/customers/{JORDAN_ID}/cards"
CARD_FIELDS = {
    "card_id",
    "product_name",
    "masked_number",
    "last_four",
    "status",
    "expiry_month",
    "expiry_year",
    "available_actions",
}


def stored_status(db: Session, public_id: str) -> CardStatus:
    db.expire_all()
    return db.scalars(select(DebitCard.status).where(DebitCard.public_id == public_id)).one()


# --- Read ---------------------------------------------------------------------


def test_ac6_list_returns_only_own_cards_in_creation_order(client: TestClient) -> None:
    response = client.get(CARDS)
    assert response.status_code == 200
    ids = [card["card_id"] for card in response.json()["cards"]]
    assert ids == [JORDAN_ACTIVE_CARD, JORDAN_BLOCKED_CARD, JORDAN_INACTIVE_CARD]
    assert SAM_CARD not in ids


def test_ac7_card_fields_and_masking(client: TestClient) -> None:
    body = client.get(CARDS).json()
    assert set(body) == {"cards"}
    for card in body["cards"]:
        assert set(card) == CARD_FIELDS
        assert card["masked_number"] == f"**** **** **** {card['last_four']}"
        assert len(card["last_four"]) == 4 and card["last_four"].isdigit()
    assert body["cards"][0] == {
        "card_id": JORDAN_ACTIVE_CARD,
        "product_name": "Everyday Debit",
        "masked_number": "**** **** **** 4821",
        "last_four": "4821",
        "status": "ACTIVE",
        "expiry_month": 8,
        "expiry_year": 2029,
        "available_actions": ["BLOCK"],
    }


@pytest.mark.parametrize(
    ("card_id", "status", "actions"),
    [
        (JORDAN_ACTIVE_CARD, "ACTIVE", ["BLOCK"]),
        (JORDAN_BLOCKED_CARD, "BLOCKED", ["UNBLOCK"]),
        (JORDAN_INACTIVE_CARD, "INACTIVE", []),
    ],
)
def test_ac8_card_details_with_available_actions(
    client: TestClient, card_id: str, status: str, actions: list[str]
) -> None:
    response = client.get(f"{CARDS}/{card_id}")
    assert response.status_code == 200
    body = response.json()
    assert set(body) == CARD_FIELDS
    assert body["card_id"] == card_id
    assert body["status"] == status
    assert body["available_actions"] == actions


@pytest.mark.parametrize("customer_id", [SAM_ID, UNKNOWN_ID])
@pytest.mark.parametrize("suffix", ["", f"/{SAM_CARD}", f"/{JORDAN_ACTIVE_CARD}"])
def test_ac9_other_or_unknown_customer_card_paths_return_404(
    client: TestClient, customer_id: str, suffix: str
) -> None:
    response = client.get(f"/api/v1/customers/{customer_id}/cards{suffix}")
    assert_error(response, 404, "CUSTOMER_NOT_FOUND")


def test_ac10_unknown_and_other_customers_card_return_identical_404(client: TestClient) -> None:
    other = client.get(f"{CARDS}/{SAM_CARD}")
    unknown = client.get(f"{CARDS}/{UNKNOWN_ID}")
    assert_error(other, 404, "CARD_NOT_FOUND")
    assert other.json() == unknown.json()


def test_ac11_customer_without_cards_gets_empty_list(make_app, no_cards_customer: str) -> None:
    client = TestClient(make_app(override_identity=no_cards_customer))
    response = client.get(f"/api/v1/customers/{no_cards_customer}/cards")
    assert response.status_code == 200
    assert response.json() == {"cards": []}


# --- Status changes -----------------------------------------------------------


def test_ac12_block_active_card(client: TestClient, db: Session) -> None:
    response = client.post(f"{CARDS}/{JORDAN_ACTIVE_CARD}/block")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "BLOCKED"
    assert body["available_actions"] == ["UNBLOCK"]
    assert stored_status(db, JORDAN_ACTIVE_CARD) == CardStatus.BLOCKED
    assert client.get(f"{CARDS}/{JORDAN_ACTIVE_CARD}").json()["status"] == "BLOCKED"


def test_ac13_unblock_blocked_card(client: TestClient, db: Session) -> None:
    response = client.post(f"{CARDS}/{JORDAN_BLOCKED_CARD}/unblock")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ACTIVE"
    assert body["available_actions"] == ["BLOCK"]
    assert stored_status(db, JORDAN_BLOCKED_CARD) == CardStatus.ACTIVE


@pytest.mark.parametrize(
    ("card_id", "action", "status"),
    [(JORDAN_BLOCKED_CARD, "block", "BLOCKED"), (JORDAN_ACTIVE_CARD, "unblock", "ACTIVE")],
)
def test_ac14_repeated_action_is_idempotent(
    client: TestClient, db: Session, card_id: str, action: str, status: str
) -> None:
    before = client.get(f"{CARDS}/{card_id}").json()
    response = client.post(f"{CARDS}/{card_id}/{action}")
    assert response.status_code == 200
    assert response.json() == before
    assert stored_status(db, card_id) == status


def test_ac14_block_twice_returns_200_both_times(client: TestClient) -> None:
    first = client.post(f"{CARDS}/{JORDAN_ACTIVE_CARD}/block")
    second = client.post(f"{CARDS}/{JORDAN_ACTIVE_CARD}/block")
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()


@pytest.mark.parametrize("action", ["block", "unblock"])
def test_ac15_action_on_inactive_card_returns_409(
    client: TestClient, db: Session, action: str
) -> None:
    response = client.post(f"{CARDS}/{JORDAN_INACTIVE_CARD}/{action}")
    error = assert_error(response, 409, "INVALID_CARD_STATUS_TRANSITION")
    assert error["details"] == [{"current_status": "INACTIVE", "action": action.upper()}]
    assert stored_status(db, JORDAN_INACTIVE_CARD) == CardStatus.INACTIVE


@pytest.mark.parametrize("action", ["block", "unblock"])
@pytest.mark.parametrize(
    ("path", "code"),
    [
        (f"{CARDS}/{SAM_CARD}", "CARD_NOT_FOUND"),
        (f"/api/v1/customers/{SAM_ID}/cards/{SAM_CARD}", "CUSTOMER_NOT_FOUND"),
    ],
)
def test_ac16_action_on_other_customers_card_returns_404_without_change(
    client: TestClient, db: Session, action: str, path: str, code: str
) -> None:
    assert_error(client.post(f"{path}/{action}"), 404, code)
    assert stored_status(db, SAM_CARD) == CardStatus.ACTIVE


@pytest.mark.parametrize("action", ["block", "unblock"])
def test_ac16_action_on_unknown_card_returns_404(client: TestClient, action: str) -> None:
    assert_error(client.post(f"{CARDS}/{UNKNOWN_ID}/{action}"), 404, "CARD_NOT_FOUND")


@pytest.mark.parametrize("action", ["block", "unblock"])
def test_ac17_get_on_action_endpoint_returns_405(client: TestClient, action: str) -> None:
    response = client.get(f"{CARDS}/{JORDAN_ACTIVE_CARD}/{action}")
    assert_error(response, 405, "METHOD_NOT_ALLOWED")
