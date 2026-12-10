"""Tests for the idempotent init script and database constraints (spec AC-20, section 3.5)."""

import pytest
from sqlalchemy import Engine, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.cards.models import CardStatus, DebitCard
from app.core.database import create_db_engine
from app.customers.models import Customer
from scripts.init_db import JORDAN_ID, SAM_ID, init_db


def counts(engine: Engine) -> tuple[int, int]:
    with Session(engine) as session:
        return (
            session.scalar(select(func.count()).select_from(Customer)),
            session.scalar(select(func.count()).select_from(DebitCard)),
        )


def test_ac20_init_seeds_empty_database_once(tmp_path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}")
    try:
        assert init_db(engine) is True
        assert counts(engine) == (2, 4)

        with Session(engine) as session:
            customers = {c.public_id: c.full_name for c in session.scalars(select(Customer))}
            assert customers == {JORDAN_ID: "Jordan Avery", SAM_ID: "Sam Rivera"}
            statuses = {c.last_four: c.status for c in session.scalars(select(DebitCard))}
            assert statuses == {
                "4821": CardStatus.ACTIVE,
                "7730": CardStatus.BLOCKED,
                "1056": CardStatus.INACTIVE,
                "3392": CardStatus.ACTIVE,
            }

        assert init_db(engine) is False
        assert counts(engine) == (2, 4)
    finally:
        engine.dispose()


def test_ac20_init_does_not_overwrite_changed_data(engine: Engine) -> None:
    with Session(engine) as session:
        card = session.scalars(select(DebitCard).where(DebitCard.last_four == "4821")).one()
        card.status = CardStatus.BLOCKED
        session.commit()

    assert init_db(engine) is False
    with Session(engine) as session:
        card = session.scalars(select(DebitCard).where(DebitCard.last_four == "4821")).one()
        assert card.status == CardStatus.BLOCKED


@pytest.mark.parametrize(
    ("column", "value"),
    [("last_four", "12345"), ("last_four", "12a4"), ("expiry_month", 13)],
)
def test_check_constraints_reject_invalid_card_values(
    engine: Engine, column: str, value: object
) -> None:
    with Session(engine) as session:
        card = session.scalars(select(DebitCard)).first()
        setattr(card, column, value)
        with pytest.raises(IntegrityError):
            session.commit()


def test_check_constraint_rejects_unknown_status(engine: Engine) -> None:
    with engine.begin() as connection, pytest.raises(IntegrityError):
        connection.exec_driver_sql("UPDATE debit_cards SET status = 'STOLEN' WHERE id = 1")
