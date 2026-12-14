"""API tests for debit-card replacement (spec LB-CR-001)."""

import logging
import re
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.cards import service as card_service
from app.cards.models import CardStatus, DebitCard
from app.core import clock
from app.customers.models import MailingAddress
from app.replacements import service
from app.replacements.models import (
    ReplacementReason,
    ReplacementRequest,
    ReplacementRequestStatus,
)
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
NOW = datetime(2026, 12, 13, 15, 30, tzinfo=UTC)


@pytest.fixture(autouse=True)
def fixed_time(monkeypatch) -> None:
    set_time(monkeypatch, NOW)


def set_time(monkeypatch, now: datetime) -> None:
    monkeypatch.setattr(clock, "utc_now", lambda: now)


def make_address_ineligible(db: Session, kind: str) -> None:
    """Leave every customer without an eligible address: "missing" or "foreign"."""
    if kind == "missing":
        db.execute(delete(MailingAddress))
    else:
        db.execute(update(MailingAddress).values(country="Examplestan"))
    db.commit()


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


# --- Eligibility --------------------------------------------------------------


def eligibility_path(card_id: str, customer_id: str = JORDAN_ID) -> str:
    return f"/api/v1/customers/{customer_id}/cards/{card_id}/replacement-eligibility"


@pytest.mark.parametrize(
    ("status", "eligible", "actions"),
    [
        (CardStatus.ACTIVE, True, ["BLOCK"]),
        (CardStatus.BLOCKED, True, ["UNBLOCK"]),
        (CardStatus.INACTIVE, False, []),
        (CardStatus.REPLACED, False, []),
    ],
)
def test_lbcr001_ac8_ac9_eligibility_for_each_status(
    client: TestClient, db: Session, status: CardStatus, eligible: bool, actions: list[str]
) -> None:
    set_status(db, JORDAN_ACTIVE_CARD, status)

    response = client.get(eligibility_path(JORDAN_ACTIVE_CARD))

    assert response.status_code == 200
    assert response.json() == {
        "eligible": eligible,
        "unavailable_cause": None if eligible else "CARD_STATUS",
        "active_request": None,
    }
    card = client.get(f"{CARDS}/{JORDAN_ACTIVE_CARD}").json()
    assert card["available_actions"] == actions


def test_lbcr001_ac7_ac8_expired_card_offers_only_block(client: TestClient, monkeypatch) -> None:
    set_time(monkeypatch, datetime(2029, 8, 31, 23, 59, tzinfo=UTC))
    assert client.get(eligibility_path(JORDAN_ACTIVE_CARD)).json()["eligible"] is True

    set_time(monkeypatch, datetime(2029, 9, 1, 0, 0, tzinfo=UTC))
    assert client.get(eligibility_path(JORDAN_ACTIVE_CARD)).json() == {
        "eligible": False,
        "unavailable_cause": "CARD_EXPIRED",
        "active_request": None,
    }
    card = client.get(f"{CARDS}/{JORDAN_ACTIVE_CARD}").json()
    assert card["available_actions"] == ["BLOCK"]


def store_damaged_request(db: Session) -> None:
    """Store an active request for Jordan's active card directly."""
    card = db.scalars(select(DebitCard).where(DebitCard.public_id == JORDAN_ACTIVE_CARD)).one()
    db.add(
        ReplacementRequest(
            reference="RPL-AAAA1111",
            customer_id=card.customer_id,
            card_id=card.id,
            reason=ReplacementReason.DAMAGED,
            status=ReplacementRequestStatus.SUBMITTED,
            fee_cents=500,
            fee_currency="CAD",
            card_status_before=CardStatus.ACTIVE,
            card_status_after=CardStatus.ACTIVE,
            submitted_at=datetime(2026, 12, 1, 9, 0),
        )
    )
    db.commit()


def test_lbcr001_ac9_active_request_is_given(client: TestClient, db: Session) -> None:
    store_damaged_request(db)

    assert client.get(eligibility_path(JORDAN_ACTIVE_CARD)).json() == {
        "eligible": False,
        "unavailable_cause": "ALREADY_REQUESTED",
        "active_request": {
            "reference": "RPL-AAAA1111",
            "reason": "DAMAGED",
            "submitted_at": "2026-12-01T09:00:00Z",
        },
    }


@pytest.mark.parametrize("address", ["missing", "foreign"])
def test_lbcr001_ac48_no_eligible_address_is_the_cause(
    client: TestClient, db: Session, address: str
) -> None:
    make_address_ineligible(db, address)

    for card_id in (JORDAN_ACTIVE_CARD, JORDAN_BLOCKED_CARD):
        assert client.get(eligibility_path(card_id)).json() == {
            "eligible": False,
            "unavailable_cause": "NO_ELIGIBLE_ADDRESS",
            "active_request": None,
        }
    inactive = client.get(eligibility_path(JORDAN_INACTIVE_CARD)).json()
    assert inactive["unavailable_cause"] == "CARD_STATUS"


@pytest.mark.parametrize("identity", [None, UNKNOWN_ID])
def test_lbcr001_ac20_eligibility_requires_a_known_identity(make_app, identity) -> None:
    client = TestClient(make_app(simulated_customer_id=identity))
    assert_error(client.get(eligibility_path(JORDAN_ACTIVE_CARD)), 401, "NOT_AUTHENTICATED")


@pytest.mark.parametrize("customer_id", [SAM_ID, UNKNOWN_ID])
def test_lbcr001_ac21_eligibility_for_another_customer(client: TestClient, customer_id) -> None:
    response = client.get(eligibility_path(SAM_CARD, customer_id))
    assert_error(response, 404, "CUSTOMER_NOT_FOUND")


def test_lbcr001_ac22_eligibility_for_another_customers_card(client: TestClient) -> None:
    others, unknown = (client.get(eligibility_path(card)) for card in (SAM_CARD, UNKNOWN_ID))
    assert_error(others, 404, "CARD_NOT_FOUND")
    assert (others.status_code, others.json()) == (unknown.status_code, unknown.json())


# --- Options ------------------------------------------------------------------

ADDRESS_MARKERS = ("Harbour", "Apt 4B", "Lumenville", "Z1A", "Orchard", "Brightwater", "Z3B")
JORDAN_ADDRESS = {
    "line1": "12 Harbour Lane",
    "line2": "Apt 4B",
    "city": "Lumenville",
    "province": "ON",
    "postal_code": "Z1A 2B3",
    "country": "Canada",
}
SAM_ADDRESS = {
    "line1": "48 Orchard Road",
    "line2": None,
    "city": "Brightwater",
    "province": "BC",
    "postal_code": "Z3B 9C4",
    "country": "Canada",
}
REASONS = [
    {
        "reason": "LOST",
        "fee": {"amount": "10.00", "currency": "CAD"},
        "card_effect": "DISABLED_AT_SUBMISSION",
    },
    {
        "reason": "STOLEN",
        "fee": {"amount": "0.00", "currency": "CAD"},
        "card_effect": "DISABLED_AT_SUBMISSION",
    },
    {
        "reason": "DAMAGED",
        "fee": {"amount": "5.00", "currency": "CAD"},
        "card_effect": "DEACTIVATED_ON_REPLACEMENT_ACTIVATION",
    },
]


def options_path(card_id: str, customer_id: str = JORDAN_ID) -> str:
    return f"/api/v1/customers/{customer_id}/cards/{card_id}/replacement-options"


def assert_refused(response, status_code: int, code: str) -> dict:
    """Assert a refusal, and that it contains no address."""
    for marker in ADDRESS_MARKERS:
        assert marker not in response.text
    return assert_error(response, status_code, code)


@pytest.mark.parametrize(
    ("identity", "card_id", "card", "address"),
    [
        (JORDAN_ID, JORDAN_ACTIVE_CARD, ("Everyday Debit", "4821", "ACTIVE"), JORDAN_ADDRESS),
        (JORDAN_ID, JORDAN_BLOCKED_CARD, ("Travel Debit", "7730", "BLOCKED"), JORDAN_ADDRESS),
        (SAM_ID, SAM_CARD, ("Everyday Debit", "3392", "ACTIVE"), SAM_ADDRESS),
    ],
)
def test_lbcr001_ac1_to_ac5_ac24_ac36_ac42_options(
    make_app, identity: str, card_id: str, card: tuple[str, str, str], address: dict
) -> None:
    """The whole response is compared, so an added internal identifier would fail the test."""
    client = TestClient(make_app(override_identity=identity))

    response = client.get(options_path(card_id, identity))

    product_name, last_four, status = card
    assert response.status_code == 200
    assert response.json() == {
        "card": {
            "card_id": card_id,
            "product_name": product_name,
            "masked_number": f"**** **** **** {last_four}",
            "last_four": last_four,
            "status": status,
        },
        "reasons": REASONS,
        "mailing_address": address,
        "delivery_estimate": {"min_business_days": 5, "max_business_days": 7},
    }


@pytest.mark.parametrize("status", [CardStatus.INACTIVE, CardStatus.REPLACED])
def test_lbcr001_ac6_options_refused_for_card_status(
    client: TestClient, db: Session, status: CardStatus
) -> None:
    set_status(db, JORDAN_ACTIVE_CARD, status)
    error = assert_refused(
        client.get(options_path(JORDAN_ACTIVE_CARD)), 409, "CARD_NOT_ELIGIBLE_FOR_REPLACEMENT"
    )
    assert error["details"] == [{"cause": "CARD_STATUS", "current_status": status.value}]


def test_lbcr001_ac7_options_refused_for_an_expired_card(client: TestClient, monkeypatch) -> None:
    set_time(monkeypatch, datetime(2029, 8, 31, 23, 59, tzinfo=UTC))
    assert client.get(options_path(JORDAN_ACTIVE_CARD)).status_code == 200

    set_time(monkeypatch, datetime(2029, 9, 1, 0, 0, tzinfo=UTC))
    error = assert_refused(
        client.get(options_path(JORDAN_ACTIVE_CARD)), 409, "CARD_NOT_ELIGIBLE_FOR_REPLACEMENT"
    )
    assert error["details"] == [{"cause": "CARD_EXPIRED"}]


def test_lbcr001_ac17_options_refused_when_already_requested(
    client: TestClient, db: Session
) -> None:
    store_damaged_request(db)
    error = assert_refused(
        client.get(options_path(JORDAN_ACTIVE_CARD)), 409, "REPLACEMENT_ALREADY_REQUESTED"
    )
    assert error["details"] == [
        {"reference": "RPL-AAAA1111", "submitted_at": "2026-12-01T09:00:00Z"}
    ]


def test_lbcr001_ac46_ac47_options_refused_without_an_eligible_address(
    client: TestClient, db: Session
) -> None:
    refusals = []
    for address in ("foreign", "missing"):
        make_address_ineligible(db, address)
        for card_id in (JORDAN_ACTIVE_CARD, JORDAN_BLOCKED_CARD):
            response = client.get(options_path(card_id))
            error = assert_refused(response, 409, "NO_ELIGIBLE_ADDRESS")
            assert error["details"] == []
            assert "address-update process" in error["message"]
            assert "Examplestan" not in response.text
            refusals.append(response.json())
    assert all(refusal == refusals[0] for refusal in refusals)


@pytest.mark.parametrize("identity", [None, UNKNOWN_ID])
def test_lbcr001_ac20_options_require_a_known_identity(make_app, identity) -> None:
    client = TestClient(make_app(simulated_customer_id=identity))
    assert_refused(client.get(options_path(JORDAN_ACTIVE_CARD)), 401, "NOT_AUTHENTICATED")


@pytest.mark.parametrize("customer_id", [SAM_ID, UNKNOWN_ID])
def test_lbcr001_ac21_ac33_options_for_another_customer(client: TestClient, customer_id) -> None:
    assert_refused(client.get(options_path(SAM_CARD, customer_id)), 404, "CUSTOMER_NOT_FOUND")


def test_lbcr001_ac22_ac33_options_for_another_customers_card(client: TestClient) -> None:
    others, unknown = (client.get(options_path(card)) for card in (SAM_CARD, UNKNOWN_ID))
    assert_refused(others, 404, "CARD_NOT_FOUND")
    assert (others.status_code, others.json()) == (unknown.status_code, unknown.json())


# --- Submission ---------------------------------------------------------------

LOST = {"reason": "LOST", "confirmed": True}
STOLEN = {"reason": "STOLEN", "confirmed": True}
DAMAGED = {"reason": "DAMAGED", "confirmed": True}


def requests_path(card_id: str, customer_id: str = JORDAN_ID) -> str:
    return f"/api/v1/customers/{customer_id}/cards/{card_id}/replacement-requests"


def request_count(db: Session) -> int:
    db.expire_all()
    return db.scalar(select(func.count()).select_from(ReplacementRequest))


@pytest.mark.parametrize(
    ("card_id", "body", "fee", "card_status", "actions"),
    [
        (JORDAN_ACTIVE_CARD, LOST, "10.00", "REPLACED", []),
        (JORDAN_BLOCKED_CARD, LOST, "10.00", "REPLACED", []),
        (JORDAN_ACTIVE_CARD, STOLEN, "0.00", "REPLACED", []),
        (JORDAN_BLOCKED_CARD, STOLEN, "0.00", "REPLACED", []),
        (JORDAN_ACTIVE_CARD, DAMAGED, "5.00", "ACTIVE", ["BLOCK"]),
        (JORDAN_BLOCKED_CARD, DAMAGED, "5.00", "BLOCKED", ["UNBLOCK"]),
    ],
)
def test_lbcr001_ac10_ac11_ac12_ac14_ac39_ac40_ac42_accepted_request(
    client: TestClient,
    db: Session,
    card_id: str,
    body: dict,
    fee: str,
    card_status: str,
    actions: list[str],
) -> None:
    disclosed = client.get(options_path(card_id)).json()

    response = client.post(requests_path(card_id), json=body)

    assert response.status_code == 201
    confirmation = response.json()
    reference = confirmation["reference"]
    assert re.fullmatch(r"RPL-[A-Z0-9]{8}", reference)
    # The whole response is compared, so an added internal identifier would fail (AC-24).
    assert confirmation == {
        "reference": reference,
        "status": "SUBMITTED",
        "reason": body["reason"],
        "submitted_at": "2026-12-13T15:30:00Z",
        "fee": {"amount": fee, "currency": "CAD"},
        "card_status": card_status,
        "delivery_estimate": {"min_business_days": 5, "max_business_days": 7},
    }
    disclosed_fees = {option["reason"]: option["fee"] for option in disclosed["reasons"]}
    assert confirmation["fee"] == disclosed_fees[body["reason"]]
    assert confirmation["delivery_estimate"] == disclosed["delivery_estimate"]

    # Both the request and the card status are still in place afterwards.
    card = client.get(f"{CARDS}/{card_id}").json()
    assert (card["status"], card["available_actions"]) == (card_status, actions)
    assert client.get(eligibility_path(card_id)).json() == {
        "eligible": False,
        "unavailable_cause": "ALREADY_REQUESTED",
        "active_request": {
            "reference": reference,
            "reason": body["reason"],
            "submitted_at": "2026-12-13T15:30:00Z",
        },
    }
    assert request_count(db) == 1


def test_lbcr001_ac36_fee_is_the_same_for_another_customer(make_app) -> None:
    client = TestClient(make_app(override_identity=SAM_ID))
    response = client.post(requests_path(SAM_CARD, SAM_ID), json=LOST)
    assert response.status_code == 201
    assert response.json()["fee"] == {"amount": "10.00", "currency": "CAD"}


def test_lbcr001_ac15_references_are_unique(client: TestClient) -> None:
    first = client.post(requests_path(JORDAN_ACTIVE_CARD), json=LOST).json()
    second = client.post(requests_path(JORDAN_BLOCKED_CARD), json=LOST).json()
    assert first["reference"] != second["reference"]


INVALID_BODIES = [
    {},
    {"confirmed": True},
    {"reason": None, "confirmed": True},
    {"reason": "EXPIRED", "confirmed": True},
    {"reason": "Expired", "confirmed": True},
    {"reason": "lost", "confirmed": True},
    {"reason": "LOST"},
    {"reason": "LOST", "confirmed": None},
    {"reason": "LOST", "confirmed": False},
    {"reason": "LOST", "confirmed": 1},
    {"reason": "LOST", "confirmed": "true"},
]


@pytest.mark.parametrize("body", INVALID_BODIES)
def test_lbcr001_ac16_invalid_submission_is_refused(
    client: TestClient, db: Session, body: dict
) -> None:
    response = client.post(requests_path(JORDAN_ACTIVE_CARD), json=body)

    error = assert_refused(response, 422, "VALIDATION_ERROR")
    assert error["details"]
    assert request_count(db) == 0
    assert stored_status(db, JORDAN_ACTIVE_CARD) == CardStatus.ACTIVE


@pytest.mark.parametrize("content", [None, "", "not json"])
def test_lbcr001_ac16_missing_or_malformed_body_is_refused(
    client: TestClient, db: Session, content: str | None
) -> None:
    response = client.post(
        requests_path(JORDAN_ACTIVE_CARD),
        content=content,
        headers={"Content-Type": "application/json"},
    )
    assert_refused(response, 422, "VALIDATION_ERROR")
    assert request_count(db) == 0


def test_lbcr001_ac17_second_damaged_request_is_refused(client: TestClient, db: Session) -> None:
    first = client.post(requests_path(JORDAN_ACTIVE_CARD), json=DAMAGED).json()

    responses = [
        client.post(requests_path(JORDAN_ACTIVE_CARD), json=DAMAGED),
        client.post(requests_path(JORDAN_ACTIVE_CARD), json=LOST),
        client.get(options_path(JORDAN_ACTIVE_CARD)),
    ]

    for response in responses:
        error = assert_refused(response, 409, "REPLACEMENT_ALREADY_REQUESTED")
        assert error["details"] == [
            {"reference": first["reference"], "submitted_at": first["submitted_at"]}
        ]
    assert request_count(db) == 1
    assert stored_status(db, JORDAN_ACTIVE_CARD) == CardStatus.ACTIVE


def test_lbcr001_submission_time_has_one_format(client: TestClient, monkeypatch) -> None:
    """The same string is given on confirmation, on refusal, and with the card."""
    set_time(monkeypatch, datetime(2026, 12, 13, 15, 30, 5, 120000, tzinfo=UTC))
    confirmed = client.post(requests_path(JORDAN_ACTIVE_CARD), json=DAMAGED).json()
    refused = client.post(requests_path(JORDAN_ACTIVE_CARD), json=DAMAGED).json()
    eligibility = client.get(eligibility_path(JORDAN_ACTIVE_CARD)).json()
    assert confirmed["submitted_at"].startswith("2026-12-13T15:30:05.12")
    assert confirmed["submitted_at"].endswith("Z")
    assert refused["error"]["details"][0]["submitted_at"] == confirmed["submitted_at"]
    assert eligibility["active_request"]["submitted_at"] == confirmed["submitted_at"]


@pytest.mark.parametrize("body", [LOST, STOLEN])
def test_lbcr001_ac18_replaced_card_is_reported_as_already_requested(
    client: TestClient, db: Session, body: dict
) -> None:
    first = client.post(requests_path(JORDAN_ACTIVE_CARD), json=body).json()
    assert first["card_status"] == "REPLACED"

    response = client.post(requests_path(JORDAN_ACTIVE_CARD), json=body)

    error = assert_refused(response, 409, "REPLACEMENT_ALREADY_REQUESTED")
    assert error["details"][0]["reference"] == first["reference"]
    assert request_count(db) == 1


@pytest.mark.parametrize("status", [CardStatus.INACTIVE, CardStatus.REPLACED])
def test_lbcr001_ac6_submission_refused_for_card_status(
    client: TestClient, db: Session, status: CardStatus
) -> None:
    set_status(db, JORDAN_ACTIVE_CARD, status)
    response = client.post(requests_path(JORDAN_ACTIVE_CARD), json=LOST)
    error = assert_refused(response, 409, "CARD_NOT_ELIGIBLE_FOR_REPLACEMENT")
    assert error["details"] == [{"cause": "CARD_STATUS", "current_status": status.value}]
    assert request_count(db) == 0
    assert stored_status(db, JORDAN_ACTIVE_CARD) == status


def test_lbcr001_ac7_submission_refused_for_an_expired_card(
    client: TestClient, db: Session, monkeypatch
) -> None:
    set_time(monkeypatch, datetime(2029, 9, 1, 0, 0, tzinfo=UTC))
    response = client.post(requests_path(JORDAN_ACTIVE_CARD), json=LOST)
    error = assert_refused(response, 409, "CARD_NOT_ELIGIBLE_FOR_REPLACEMENT")
    assert error["details"] == [{"cause": "CARD_EXPIRED"}]
    assert request_count(db) == 0
    assert stored_status(db, JORDAN_ACTIVE_CARD) == CardStatus.ACTIVE

    set_time(monkeypatch, datetime(2029, 8, 31, 23, 59, tzinfo=UTC))
    assert client.post(requests_path(JORDAN_ACTIVE_CARD), json=LOST).status_code == 201


@pytest.mark.parametrize("address", ["missing", "foreign"])
@pytest.mark.parametrize(
    ("card_id", "status"),
    [(JORDAN_ACTIVE_CARD, CardStatus.ACTIVE), (JORDAN_BLOCKED_CARD, CardStatus.BLOCKED)],
)
def test_lbcr001_ac46_ac47_submission_refused_when_the_address_stops_being_eligible(
    client: TestClient, db: Session, card_id: str, status: CardStatus, address: str
) -> None:
    assert client.get(options_path(card_id)).status_code == 200
    make_address_ineligible(db, address)

    response = client.post(requests_path(card_id), json=LOST)

    assert_refused(response, 409, "NO_ELIGIBLE_ADDRESS")
    assert "Examplestan" not in response.text
    assert response.json() == client.get(options_path(card_id)).json()
    assert request_count(db) == 0
    assert stored_status(db, card_id) == status


def test_lbcr001_ac48_other_causes_come_before_the_address(
    client: TestClient, db: Session, monkeypatch
) -> None:
    assert client.post(requests_path(JORDAN_BLOCKED_CARD), json=DAMAGED).status_code == 201
    make_address_ineligible(db, "missing")

    requested = client.post(requests_path(JORDAN_BLOCKED_CARD), json=LOST)
    assert_refused(requested, 409, "REPLACEMENT_ALREADY_REQUESTED")
    inactive = client.post(requests_path(JORDAN_INACTIVE_CARD), json=LOST)
    error = assert_refused(inactive, 409, "CARD_NOT_ELIGIBLE_FOR_REPLACEMENT")
    assert error["details"][0]["cause"] == "CARD_STATUS"
    set_time(monkeypatch, datetime(2029, 9, 1, 0, 0, tzinfo=UTC))
    expired = client.post(requests_path(JORDAN_ACTIVE_CARD), json=LOST)
    error = assert_refused(expired, 409, "CARD_NOT_ELIGIBLE_FOR_REPLACEMENT")
    assert error["details"] == [{"cause": "CARD_EXPIRED"}]


@pytest.mark.parametrize("body", [LOST, {}])
@pytest.mark.parametrize("identity", [None, UNKNOWN_ID])
def test_lbcr001_ac20_submission_requires_a_known_identity(
    make_app, db: Session, identity: str | None, body: dict
) -> None:
    client = TestClient(make_app(simulated_customer_id=identity))
    response = client.post(requests_path(JORDAN_ACTIVE_CARD), json=body)
    assert_refused(response, 401, "NOT_AUTHENTICATED")
    assert request_count(db) == 0
    assert stored_status(db, JORDAN_ACTIVE_CARD) == CardStatus.ACTIVE


@pytest.mark.parametrize("body", [LOST, {}])
@pytest.mark.parametrize("customer_id", [SAM_ID, UNKNOWN_ID])
def test_lbcr001_ac21_ac33_submission_for_another_customer(
    client: TestClient, db: Session, customer_id: str, body: dict
) -> None:
    response = client.post(requests_path(SAM_CARD, customer_id), json=body)
    assert_refused(response, 404, "CUSTOMER_NOT_FOUND")
    assert request_count(db) == 0
    assert stored_status(db, SAM_CARD) == CardStatus.ACTIVE


@pytest.mark.parametrize("body", [LOST, {}])
def test_lbcr001_ac22_ac33_submission_for_another_customers_card(
    client: TestClient, db: Session, body: dict
) -> None:
    """An invalid body does not reveal whether the card exists."""
    others, unknown = (
        client.post(requests_path(card), json=body) for card in (SAM_CARD, UNKNOWN_ID)
    )
    assert_refused(others, 404, "CARD_NOT_FOUND")
    assert (others.status_code, others.json()) == (unknown.status_code, unknown.json())
    assert request_count(db) == 0
    assert stored_status(db, SAM_CARD) == CardStatus.ACTIVE


def test_lbcr001_ac23_requests_cannot_be_listed_or_retrieved(
    client: TestClient, db: Session
) -> None:
    path = requests_path(JORDAN_ACTIVE_CARD)
    assert_refused(client.get(path), 405, "METHOD_NOT_ALLOWED")
    assert request_count(db) == 0
    assert stored_status(db, JORDAN_ACTIVE_CARD) == CardStatus.ACTIVE

    reference = client.post(path, json=DAMAGED).json()["reference"]
    assert_refused(client.get(f"{path}/{reference}"), 404, "NOT_FOUND")
    assert_refused(client.get(path), 405, "METHOD_NOT_ALLOWED")
    assert request_count(db) == 1
    assert stored_status(db, JORDAN_ACTIVE_CARD) == CardStatus.ACTIVE


@pytest.mark.parametrize("body", [LOST, DAMAGED])
def test_lbcr001_ac24_log_identifies_the_request_without_private_data(
    client: TestClient, caplog, monkeypatch, body: dict
) -> None:
    monkeypatch.setattr(service, "_generate_reference", lambda: "RPL-AAAA1111")
    with caplog.at_level(logging.DEBUG):
        response = client.post(requests_path(JORDAN_ACTIVE_CARD), json=body)
    assert response.status_code == 201

    (record,) = [r for r in caplog.records if r.name == "app.replacements.service"]
    assert record.levelno == logging.INFO
    after = response.json()["card_status"]
    assert record.getMessage() == (
        f"Replacement requested: reference=RPL-AAAA1111 customer_id={JORDAN_ID}"
        f" card_id={JORDAN_ACTIVE_CARD} reason={body['reason']} from=ACTIVE to={after}"
    )
    assert record.request_id == response.headers["X-Request-ID"]
    for marker in ("4821", "****", *ADDRESS_MARKERS):
        assert marker not in caplog.text


def test_lbcr001_ac26_block_and_unblock_with_an_active_damaged_request(
    client: TestClient, db: Session
) -> None:
    card = f"{CARDS}/{JORDAN_ACTIVE_CARD}"
    assert client.post(requests_path(JORDAN_ACTIVE_CARD), json=DAMAGED).status_code == 201

    for action, status, offered in [
        ("block", "BLOCKED", ["UNBLOCK"]),
        ("block", "BLOCKED", ["UNBLOCK"]),
        ("unblock", "ACTIVE", ["BLOCK"]),
    ]:
        response = client.post(f"{card}/{action}")
        assert response.status_code == 200
        assert (response.json()["status"], response.json()["available_actions"]) == (
            status,
            offered,
        )
    assert request_count(db) == 1


def test_lbcr001_ac25_lost_card_cannot_be_unblocked(client: TestClient, db: Session) -> None:
    assert client.post(requests_path(JORDAN_BLOCKED_CARD), json=LOST).status_code == 201
    error = assert_error(
        client.post(f"{CARDS}/{JORDAN_BLOCKED_CARD}/unblock"),
        409,
        "INVALID_CARD_STATUS_TRANSITION",
    )
    assert error["details"] == [{"current_status": "REPLACED", "action": "UNBLOCK"}]
    assert stored_status(db, JORDAN_BLOCKED_CARD) == CardStatus.REPLACED


def test_lbcr001_ac34_supplied_address_has_no_effect(client: TestClient, db: Session) -> None:
    supplied = {**JORDAN_ADDRESS, "line1": "9 Sample Street"}
    response = client.post(
        requests_path(JORDAN_ACTIVE_CARD), json={**LOST, "mailing_address": supplied}
    )
    assert response.status_code == 201
    assert "Sample Street" not in response.text
    # The address is still the registered one when the other card is reviewed.
    options = client.get(options_path(JORDAN_BLOCKED_CARD)).json()
    assert options["mailing_address"] == JORDAN_ADDRESS
    assert db.scalar(select(func.count()).select_from(MailingAddress)) == 2


def test_lbcr001_ac44_unexpected_failure_records_nothing(
    make_app, db: Session, monkeypatch
) -> None:
    def fail(*_args) -> bool:
        raise RuntimeError("simulated failure")

    client = TestClient(make_app(override_identity=JORDAN_ID), raise_server_exceptions=False)
    with monkeypatch.context() as patch:
        patch.setattr(card_service, "set_status_if_current", fail)
        response = client.post(requests_path(JORDAN_ACTIVE_CARD), json=LOST)

    assert_refused(response, 500, "INTERNAL_ERROR")
    assert "RPL-" not in response.text
    assert request_count(db) == 0
    assert stored_status(db, JORDAN_ACTIVE_CARD) == CardStatus.ACTIVE

    # The customer can try again.
    assert client.post(requests_path(JORDAN_ACTIVE_CARD), json=LOST).status_code == 201


# --- Pages --------------------------------------------------------------------


def test_lbcr001_replacement_page_and_script_are_served(client: TestClient) -> None:
    page = client.get("/replace-card.html")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    assert "/static/js/replace-card.js" in page.text
    assert client.get("/static/js/replace-card.js").status_code == 200
