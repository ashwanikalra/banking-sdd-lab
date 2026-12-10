"""Idempotent database initialisation: create the schema and seed fictional data.

Run from the repository root:  python -m scripts.init_db
Seed data is inserted only when the database has no customers.
"""

import logging
from datetime import date

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.cards.models import CardStatus, DebitCard
from app.core.config import get_settings
from app.core.database import Base, create_db_engine
from app.core.logging_setup import configure_logging
from app.customers.models import Customer

logger = logging.getLogger(__name__)

# All data below is fictional (standard C1). Only the last four digits of a card exist.
JORDAN_ID = "6f1c2a4e-8b3d-4e5f-9a7b-1c2d3e4f5a60"
SAM_ID = "8a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"

SEED_CUSTOMERS = [
    {
        "public_id": JORDAN_ID,
        "full_name": "Jordan Avery",
        "email": "jordan.avery@example.com",
        "customer_since": date(2019, 4, 12),
        "cards": [
            (
                "c1a0e7d2-3b4c-4d5e-8f60-718293a4b5c6",
                "Everyday Debit",
                "4821",
                8,
                2029,
                CardStatus.ACTIVE,
            ),
            (
                "c2b1f8e3-4c5d-4e6f-9071-8293a4b5c6d7",
                "Travel Debit",
                "7730",
                3,
                2028,
                CardStatus.BLOCKED,
            ),
            (
                "c3c2a9f4-5d6e-4f70-a182-93a4b5c6d7e8",
                "Everyday Debit",
                "1056",
                11,
                2027,
                CardStatus.INACTIVE,
            ),
        ],
    },
    {
        "public_id": SAM_ID,
        "full_name": "Sam Rivera",
        "email": "sam.rivera@example.com",
        "customer_since": date(2021, 9, 30),
        "cards": [
            (
                "c4d3bafe-6e7f-4081-b293-a4b5c6d7e8f9",
                "Everyday Debit",
                "3392",
                5,
                2030,
                CardStatus.ACTIVE,
            ),
        ],
    },
]


def init_db(engine: Engine) -> bool:
    """Create missing tables and seed data if empty. Returns True if data was seeded."""
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        if session.scalar(select(func.count()).select_from(Customer)):
            return False
        for seed in SEED_CUSTOMERS:
            customer = Customer(
                public_id=seed["public_id"],
                full_name=seed["full_name"],
                email=seed["email"],
                customer_since=seed["customer_since"],
            )
            session.add(customer)
            session.flush()
            for public_id, product, last_four, month, year, status in seed["cards"]:
                session.add(
                    DebitCard(
                        public_id=public_id,
                        customer_id=customer.id,
                        product_name=product,
                        last_four=last_four,
                        expiry_month=month,
                        expiry_year=year,
                        status=status,
                    )
                )
        session.commit()
    return True


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_db_engine(settings.database_url)
    seeded = init_db(engine)
    logger.info("Database ready (%s).", "seeded" if seeded else "already initialised")


if __name__ == "__main__":
    main()
