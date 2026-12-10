"""API tests for customer endpoints (spec AC-1 to AC-5)."""

import pytest
from fastapi.testclient import TestClient

from tests.conftest import (
    JORDAN_ACTIVE_CARD,
    JORDAN_ID,
    SAM_ID,
    UNKNOWN_ID,
    assert_error,
)

JORDAN_PROFILE = {
    "customer_id": JORDAN_ID,
    "full_name": "Jordan Avery",
    "email": "jordan.avery@example.com",
    "customer_since": "2019-04-12",
}

CUSTOMER_ENDPOINTS = [
    ("GET", "/api/v1/customers/me"),
    ("GET", f"/api/v1/customers/{JORDAN_ID}"),
    ("GET", f"/api/v1/customers/{JORDAN_ID}/cards"),
    ("GET", f"/api/v1/customers/{JORDAN_ID}/cards/{JORDAN_ACTIVE_CARD}"),
    ("POST", f"/api/v1/customers/{JORDAN_ID}/cards/{JORDAN_ACTIVE_CARD}/block"),
    ("POST", f"/api/v1/customers/{JORDAN_ID}/cards/{JORDAN_ACTIVE_CARD}/unblock"),
]


def test_ac1_get_me_returns_authenticated_profile(client: TestClient) -> None:
    response = client.get("/api/v1/customers/me")
    assert response.status_code == 200
    assert response.json() == JORDAN_PROFILE


def test_ac1_identity_from_simulated_customer_setting(make_app) -> None:
    client = TestClient(make_app(simulated_customer_id=SAM_ID))
    response = client.get("/api/v1/customers/me")
    assert response.status_code == 200
    assert response.json()["full_name"] == "Sam Rivera"


def test_ac2_get_own_customer_by_id(client: TestClient) -> None:
    response = client.get(f"/api/v1/customers/{JORDAN_ID}")
    assert response.status_code == 200
    assert response.json() == JORDAN_PROFILE


def test_ac3_unknown_customer_returns_404(client: TestClient) -> None:
    assert_error(client.get(f"/api/v1/customers/{UNKNOWN_ID}"), 404, "CUSTOMER_NOT_FOUND")


def test_ac4_other_customer_returns_same_404_as_unknown(client: TestClient) -> None:
    other = client.get(f"/api/v1/customers/{SAM_ID}")
    unknown = client.get(f"/api/v1/customers/{UNKNOWN_ID}")
    assert_error(other, 404, "CUSTOMER_NOT_FOUND")
    assert other.json() == unknown.json()


@pytest.mark.parametrize("simulated_id", [None, UNKNOWN_ID])
@pytest.mark.parametrize(("method", "path"), CUSTOMER_ENDPOINTS)
def test_ac5_missing_or_unknown_identity_returns_401(
    make_app, simulated_id: str | None, method: str, path: str
) -> None:
    client = TestClient(make_app(simulated_customer_id=simulated_id))
    assert_error(client.request(method, path), 401, "NOT_AUTHENTICATED")
