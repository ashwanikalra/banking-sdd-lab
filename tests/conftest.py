"""Shared fixtures. Each test gets its own temporary SQLite database with fictional seed data."""

from collections.abc import Callable, Iterator
from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.database import create_db_engine
from app.core.identity import get_authenticated_customer_id
from app.customers.models import Customer
from app.main import create_app
from scripts.init_db import JORDAN_ID, SAM_ID, init_db

# Seeded public IDs (see scripts/init_db.py).
JORDAN_ACTIVE_CARD = "c1a0e7d2-3b4c-4d5e-8f60-718293a4b5c6"
JORDAN_BLOCKED_CARD = "c2b1f8e3-4c5d-4e6f-9071-8293a4b5c6d7"
JORDAN_INACTIVE_CARD = "c3c2a9f4-5d6e-4f70-a182-93a4b5c6d7e8"
SAM_CARD = "c4d3bafe-6e7f-4081-b293-a4b5c6d7e8f9"
UNKNOWN_ID = "00000000-0000-4000-8000-000000000000"
NO_CARDS_CUSTOMER_ID = "5e5e5e5e-0000-4000-8000-000000000001"

__all__ = ["JORDAN_ID", "SAM_ID"]


@pytest.fixture
def database_url(tmp_path) -> str:
    return f"sqlite:///{(tmp_path / 'test.db').as_posix()}"


@pytest.fixture
def engine(database_url: str) -> Iterator[Engine]:
    engine = create_db_engine(database_url)
    init_db(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine: Engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture
def make_app(database_url: str, engine: Engine) -> Iterator[Callable[..., FastAPI]]:
    """Build an app on the test database. Identity comes from settings unless overridden."""
    apps: list[FastAPI] = []

    def _make(simulated_customer_id: str | None = None, override_identity: str | None = None):
        settings = Settings(
            database_url=database_url,
            simulated_customer_id=simulated_customer_id,
            log_level="INFO",
        )
        app = create_app(settings)
        if override_identity is not None:
            app.dependency_overrides[get_authenticated_customer_id] = lambda: override_identity
        apps.append(app)
        return app

    yield _make
    for app in apps:
        app.state.engine.dispose()


@pytest.fixture
def client(make_app) -> TestClient:
    """Client authenticated as the seeded customer Jordan Avery."""
    return TestClient(make_app(override_identity=JORDAN_ID))


@pytest.fixture
def no_cards_customer(db: Session) -> str:
    db.add(
        Customer(
            public_id=NO_CARDS_CUSTOMER_ID,
            full_name="Riley Chen",
            email="riley.chen@example.com",
            customer_since=date(2024, 1, 15),
        )
    )
    db.commit()
    return NO_CARDS_CUSTOMER_ID


def assert_error(response, status_code: int, code: str) -> dict:
    """Assert the standard error shape (B6) and return the error object."""
    assert response.status_code == status_code
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert isinstance(error["details"], list)
    return error
