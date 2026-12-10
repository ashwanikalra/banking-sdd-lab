"""Error-shape, privacy, and page-serving tests (spec AC-18 and AC-19, plus section 2.5)."""

import logging

from fastapi.testclient import TestClient
from sqlalchemy import Engine, inspect

from app.core.database import get_db
from tests.conftest import JORDAN_ACTIVE_CARD, JORDAN_ID, assert_error

LEAK_MARKERS = ("Traceback", "sqlalchemy", "SELECT", ".py", "RuntimeError", "boom")


def test_ac18_unknown_route_uses_standard_error_shape(client: TestClient) -> None:
    assert_error(client.get("/api/v1/does-not-exist"), 404, "NOT_FOUND")


def test_ac18_unexpected_error_returns_generic_500(make_app) -> None:
    app = make_app(override_identity=JORDAN_ID)

    def broken_db():
        raise RuntimeError("boom: secret internal detail in /app/core/database.py")

    app.dependency_overrides[get_db] = broken_db
    client = TestClient(app, raise_server_exceptions=False)

    response = client.get(f"/api/v1/customers/{JORDAN_ID}")
    error = assert_error(response, 500, "INTERNAL_ERROR")
    assert error["message"] == "An unexpected error occurred."
    for marker in LEAK_MARKERS:
        assert marker not in response.text


def test_ac18_domain_errors_do_not_leak_internals(client: TestClient) -> None:
    response = client.post(f"/api/v1/customers/{JORDAN_ID}/cards/not-a-card/block")
    assert_error(response, 404, "CARD_NOT_FOUND")
    for marker in LEAK_MARKERS:
        assert marker not in response.text


def test_ac19_schema_has_no_sensitive_card_columns(engine: Engine) -> None:
    columns = {col["name"].lower() for col in inspect(engine).get_columns("debit_cards")}
    for forbidden in ("pan", "card_number", "number", "cvv", "cvc", "pin"):
        assert forbidden not in columns
    assert "last_four" in columns


def test_ac19_block_log_identifies_card_by_public_id_only(client: TestClient, caplog) -> None:
    with caplog.at_level(logging.INFO, logger="app.cards.service"):
        response = client.post(f"/api/v1/customers/{JORDAN_ID}/cards/{JORDAN_ACTIVE_CARD}/block")
    assert response.status_code == 200
    messages = [r.getMessage() for r in caplog.records if r.name == "app.cards.service"]
    assert len(messages) == 1
    assert JORDAN_ACTIVE_CARD in messages[0]
    assert "from=ACTIVE to=BLOCKED" in messages[0]
    assert "4821" not in messages[0]
    assert "****" not in messages[0]


def test_responses_carry_request_id(client: TestClient) -> None:
    assert client.get("/api/v1/customers/me").headers["X-Request-ID"]


def test_pages_and_assets_are_served(client: TestClient) -> None:
    for path in ("/", "/cards.html"):
        response = client.get(path)
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
    for asset in ("/static/css/styles.css", "/static/js/common.js", "/static/js/card.js"):
        assert client.get(asset).status_code == 200
