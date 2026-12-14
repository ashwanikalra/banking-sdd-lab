"""Idempotent database initialisation: create or upgrade the schema and seed fictional data.

Run from the repository root:  python -m scripts.init_db
Seed data is inserted only when the database has no customers, except that seed customers
without a mailing address are given one. Existing addresses are never changed.
Before upgrading an existing database, stop the app and copy the database file.
"""

import logging
from collections.abc import Sequence
from datetime import date

from sqlalchemy import Engine, MetaData, func, select
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateTable

from app.cards.models import CardStatus, DebitCard
from app.core.config import get_settings
from app.core.database import Base, create_db_engine
from app.core.logging_setup import configure_logging
from app.customers.models import Customer, MailingAddress
from app.replacements import models as _replacement_models  # noqa: F401  (registers its table)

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
        # No real postal code starts with Z, so these cannot match a real address.
        "address": {
            "line1": "12 Harbour Lane",
            "line2": "Apt 4B",
            "city": "Lumenville",
            "province": "ON",
            "postal_code": "Z1A 2B3",
            "country": "Canada",
        },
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
        "address": {
            "line1": "48 Orchard Road",
            "line2": None,
            "city": "Brightwater",
            "province": "BC",
            "postal_code": "Z3B 9C4",
            "country": "Canada",
        },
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


def _allow_replaced_status(engine: Engine) -> None:
    """Rebuild a ``debit_cards`` table created before the REPLACED status existed.

    SQLite cannot alter a CHECK constraint, so the table is copied and swapped.
    This must run while no other table references ``debit_cards``.
    """
    cards = DebitCard.__table__
    with engine.connect() as connection:
        # The driver does not open a transaction for DDL, so open one explicitly.
        # Leaving this block without committing rolls everything back.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
        definition = connection.exec_driver_sql(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'debit_cards'"
        ).scalar()
        if definition is None or "'REPLACED'" in definition:
            return

        # The foreign key resolves only if its target is in the same metadata.
        metadata = MetaData()
        Customer.__table__.to_metadata(metadata)
        new_cards = cards.to_metadata(metadata, name="debit_cards_new")
        connection.execute(CreateTable(new_cards))

        columns = [column.name for column in cards.columns]
        connection.execute(
            new_cards.insert().from_select(columns, select(*(cards.c[name] for name in columns)))
        )
        old_count = connection.scalar(select(func.count()).select_from(cards))
        new_count = connection.scalar(select(func.count()).select_from(new_cards))
        if old_count != new_count:
            raise RuntimeError(f"debit_cards upgrade copied {new_count} of {old_count} rows.")

        connection.exec_driver_sql("DROP TABLE debit_cards")
        connection.exec_driver_sql("ALTER TABLE debit_cards_new RENAME TO debit_cards")
        for index in cards.indexes:
            index.create(connection)
        if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
            raise RuntimeError("debit_cards upgrade found rows that violate a foreign key.")
        connection.commit()
    logger.info("Upgraded debit_cards to allow the REPLACED status.")


def _seed_customers(session: Session) -> None:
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


def _customers_without_address(session: Session) -> Sequence[Customer]:
    return session.scalars(
        select(Customer)
        .outerjoin(MailingAddress, MailingAddress.customer_id == Customer.id)
        .where(MailingAddress.id.is_(None))
        .order_by(Customer.id)
    ).all()


def _add_missing_seed_addresses(session: Session) -> None:
    addresses = {seed["public_id"]: seed["address"] for seed in SEED_CUSTOMERS}
    for customer in _customers_without_address(session):
        if customer.public_id in addresses:
            session.add(MailingAddress(customer_id=customer.id, **addresses[customer.public_id]))


def init_db(engine: Engine) -> bool:
    """Create or upgrade the schema and seed data if empty. Returns True if data was seeded."""
    _allow_replaced_status(engine)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        seeded = not session.scalar(select(func.count()).select_from(Customer))
        if seeded:
            _seed_customers(session)
        _add_missing_seed_addresses(session)
        session.commit()

        without_address = [c.public_id for c in _customers_without_address(session)]
        if without_address:
            logger.warning(
                "Customers without a registered mailing address: %s", ", ".join(without_address)
            )
    return seeded


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_db_engine(settings.database_url)
    seeded = init_db(engine)
    logger.info("Database ready (%s).", "seeded" if seeded else "already initialised")


if __name__ == "__main__":
    main()
