"""Tests for upgrading a database created before LB-CR-001 (spec LB-CR-001 AC-45, AC-50).

Also covers the mailing addresses that the init script adds to a new database (AC-35).
"""

import logging
from collections.abc import Iterator

import pytest
from sqlalchemy import Connection, Engine, create_engine, event
from sqlalchemy.exc import IntegrityError

from app.core.database import create_db_engine
from scripts.init_db import init_db

# Frozen copy of the baseline schema. Do not generate it from the current models.
BASELINE_SCHEMA = (
    """
    CREATE TABLE customers (
        id INTEGER NOT NULL,
        public_id VARCHAR(36) NOT NULL,
        full_name VARCHAR(100) NOT NULL,
        email VARCHAR(254) NOT NULL,
        customer_since DATE NOT NULL,
        PRIMARY KEY (id),
        UNIQUE (public_id)
    )
    """,
    """
    CREATE TABLE debit_cards (
        id INTEGER NOT NULL,
        public_id VARCHAR(36) NOT NULL,
        customer_id INTEGER NOT NULL,
        product_name VARCHAR(100) NOT NULL,
        last_four VARCHAR(4) NOT NULL,
        expiry_month INTEGER NOT NULL,
        expiry_year INTEGER NOT NULL,
        status VARCHAR(10) NOT NULL,
        PRIMARY KEY (id),
        CONSTRAINT ck_debit_cards_last_four CHECK (
            length(last_four) = 4 AND last_four GLOB '[0-9][0-9][0-9][0-9]'),
        CONSTRAINT ck_debit_cards_expiry_month CHECK (expiry_month BETWEEN 1 AND 12),
        CONSTRAINT ck_debit_cards_expiry_year CHECK (expiry_year BETWEEN 1000 AND 9999),
        UNIQUE (public_id),
        FOREIGN KEY(customer_id) REFERENCES customers (id),
        CONSTRAINT ck_debit_cards_status CHECK (status IN ('ACTIVE', 'BLOCKED', 'INACTIVE'))
    )
    """,
    "CREATE INDEX ix_debit_cards_customer_id ON debit_cards (customer_id)",
)

# The baseline seed data, except that card 4821 was blocked since, and the primary keys
# have gaps, so that a rebuild which renumbers rows or restores seed values is detected.
BASELINE_DATA = (
    """
    INSERT INTO customers VALUES
        (1, '6f1c2a4e-8b3d-4e5f-9a7b-1c2d3e4f5a60', 'Jordan Avery',
         'jordan.avery@example.com', '2019-04-12'),
        (2, '8a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d', 'Sam Rivera',
         'sam.rivera@example.com', '2021-09-30')
    """,
    """
    INSERT INTO debit_cards VALUES
        (1, 'c1a0e7d2-3b4c-4d5e-8f60-718293a4b5c6', 1, 'Everyday Debit', '4821', 8, 2029,
         'BLOCKED'),
        (2, 'c2b1f8e3-4c5d-4e6f-9071-8293a4b5c6d7', 1, 'Travel Debit', '7730', 3, 2028,
         'BLOCKED'),
        (5, 'c3c2a9f4-5d6e-4f70-a182-93a4b5c6d7e8', 1, 'Everyday Debit', '1056', 11, 2027,
         'INACTIVE'),
        (9, 'c4d3bafe-6e7f-4081-b293-a4b5c6d7e8f9', 2, 'Everyday Debit', '3392', 5, 2030,
         'ACTIVE')
    """,
)


JORDAN_ADDRESS = ("12 Harbour Lane", "Apt 4B", "Lumenville", "ON", "Z1A 2B3", "Canada")
SAM_ADDRESS = ("48 Orchard Road", None, "Brightwater", "BC", "Z3B 9C4", "Canada")
UNLISTED_CUSTOMER_ID = "7d7d7d7d-0000-4000-8000-000000000002"


@pytest.fixture
def baseline_engine(tmp_path) -> Iterator[Engine]:
    """A baseline-schema database that has not been upgraded."""
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'baseline.db').as_posix()}")
    with engine.begin() as connection:
        for statement in (*BASELINE_SCHEMA, *BASELINE_DATA):
            connection.exec_driver_sql(statement)
    yield engine
    engine.dispose()


def rows(engine: Engine, table: str) -> list[tuple]:
    with engine.connect() as connection:
        result = connection.exec_driver_sql(f"SELECT * FROM {table} ORDER BY id")
        return [tuple(row) for row in result]


def schema(engine: Engine) -> dict[str, str | None]:
    """The stored definition of every table and index, by name."""
    with engine.connect() as connection:
        return dict(
            tuple(row) for row in connection.exec_driver_sql("SELECT name, sql FROM sqlite_master")
        )


def clauses(definition: str) -> list[str]:
    """The lines of a table definition, ignoring constraint order and name quoting.

    SQLite quotes the name of a renamed table, and the order of constraints has no meaning.
    """
    return sorted(line.strip(" \t,") for line in definition.replace('"', "").splitlines())


def test_lbcr001_ac45_upgrade_preserves_customers_and_cards(baseline_engine: Engine) -> None:
    customers, cards = rows(baseline_engine, "customers"), rows(baseline_engine, "debit_cards")
    assert len(customers) == 2 and len(cards) == 4

    assert init_db(baseline_engine) is False

    assert rows(baseline_engine, "customers") == customers
    assert rows(baseline_engine, "debit_cards") == cards


def test_lbcr001_ac45_upgraded_card_table_matches_a_new_database(
    baseline_engine: Engine, engine: Engine
) -> None:
    init_db(baseline_engine)

    upgraded, new = schema(baseline_engine), schema(engine)
    assert "debit_cards_new" not in upgraded
    assert upgraded["ix_debit_cards_customer_id"] == new["ix_debit_cards_customer_id"]
    assert clauses(upgraded["debit_cards"]) == clauses(new["debit_cards"])


def test_lbcr001_ac45_replaced_is_accepted_only_after_the_upgrade(baseline_engine: Engine) -> None:
    update = "UPDATE debit_cards SET status = 'REPLACED' WHERE id = 9"
    with baseline_engine.begin() as connection, pytest.raises(IntegrityError):
        connection.exec_driver_sql(update)

    init_db(baseline_engine)

    with baseline_engine.begin() as connection:
        connection.exec_driver_sql(update)
    assert rows(baseline_engine, "debit_cards")[-1][-1] == "REPLACED"


@pytest.mark.parametrize(
    "change",
    [
        "status = 'STOLEN'",
        "last_four = '12a4'",
        "expiry_month = 13",
        "expiry_year = 999",
        "customer_id = 99",
        "public_id = 'c1a0e7d2-3b4c-4d5e-8f60-718293a4b5c6'",
    ],
)
def test_lbcr001_ac45_upgraded_card_table_still_rejects_invalid_values(
    baseline_engine: Engine, change: str
) -> None:
    init_db(baseline_engine)
    with baseline_engine.begin() as connection, pytest.raises(IntegrityError):
        connection.exec_driver_sql(f"UPDATE debit_cards SET {change} WHERE id = 9")


def test_lbcr001_ac45_second_run_changes_nothing(baseline_engine: Engine) -> None:
    init_db(baseline_engine)
    with baseline_engine.begin() as connection:
        connection.exec_driver_sql("UPDATE debit_cards SET status = 'REPLACED' WHERE id = 1")
    before = schema(baseline_engine), rows(baseline_engine, "debit_cards")

    assert init_db(baseline_engine) is False

    assert (schema(baseline_engine), rows(baseline_engine, "debit_cards")) == before


@pytest.mark.parametrize(
    "failing_statement",
    [
        "INSERT INTO debit_cards_new",
        "DROP TABLE",
        "ALTER TABLE",
        "CREATE INDEX",
        "PRAGMA foreign_key_check",
    ],
)
def test_lbcr001_ac45_failed_upgrade_rolls_back_and_can_be_repeated(
    baseline_engine: Engine, failing_statement: str
) -> None:
    before = schema(baseline_engine), rows(baseline_engine, "debit_cards")

    def fail(
        _connection: Connection, _cursor, statement: str, _parameters, _context, _many
    ) -> None:
        if statement.startswith(failing_statement):
            raise RuntimeError("simulated failure")

    event.listen(baseline_engine, "before_cursor_execute", fail)
    with pytest.raises(RuntimeError, match="simulated failure"):
        init_db(baseline_engine)
    event.remove(baseline_engine, "before_cursor_execute", fail)
    assert (schema(baseline_engine), rows(baseline_engine, "debit_cards")) == before

    init_db(baseline_engine)
    assert "'REPLACED'" in schema(baseline_engine)["debit_cards"]
    assert rows(baseline_engine, "debit_cards") == before[1]


def test_lbcr001_ac45_incomplete_copy_is_rolled_back(baseline_engine: Engine) -> None:
    before = schema(baseline_engine), rows(baseline_engine, "debit_cards")

    @event.listens_for(baseline_engine, "before_cursor_execute", retval=True)
    def drop_a_row(
        _connection: Connection, _cursor, statement: str, parameters, _context, _many
    ) -> tuple:
        if statement.startswith("INSERT INTO debit_cards_new"):
            statement += " LIMIT 3"
        return statement, parameters

    with pytest.raises(RuntimeError, match="copied 3 of 4 rows"):
        init_db(baseline_engine)

    assert (schema(baseline_engine), rows(baseline_engine, "debit_cards")) == before


def test_lbcr001_ac45_foreign_key_violation_is_rolled_back(baseline_engine: Engine) -> None:
    # An engine without the app's connection hook does not enforce foreign keys, so the
    # orphaned card is copied and only the final check can find it.
    unenforced = create_engine(baseline_engine.url)
    try:
        with unenforced.begin() as connection:
            connection.exec_driver_sql("UPDATE debit_cards SET customer_id = 99 WHERE id = 9")
        before = schema(unenforced), rows(unenforced, "debit_cards")

        with pytest.raises(RuntimeError, match="violate a foreign key"):
            init_db(unenforced)

        assert (schema(unenforced), rows(unenforced, "debit_cards")) == before
    finally:
        unenforced.dispose()


def addresses(engine: Engine) -> dict[int, tuple]:
    """Every stored address, by the customer's primary key."""
    with engine.connect() as connection:
        result = connection.exec_driver_sql(
            "SELECT customer_id, line1, line2, city, province, postal_code, country"
            " FROM mailing_addresses"
        )
        stored = [tuple(row) for row in result]
    assert len({row[0] for row in stored}) == len(stored)
    return {row[0]: row[1:] for row in stored}


def fail_after_address_insert(
    _connection: Connection, _cursor, statement: str, _parameters, _context, _many
) -> None:
    if statement.startswith("INSERT INTO mailing_addresses"):
        raise RuntimeError("simulated failure")


def test_lbcr001_ac35_new_database_has_the_seed_addresses(tmp_path, caplog) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}")
    try:
        assert init_db(engine) is True
        # Jordan is seeded first, then Sam.
        assert addresses(engine) == {1: JORDAN_ADDRESS, 2: SAM_ADDRESS}
        before = [rows(engine, t) for t in ("customers", "debit_cards", "mailing_addresses")]

        assert init_db(engine) is False
        after = [rows(engine, t) for t in ("customers", "debit_cards", "mailing_addresses")]
        assert after == before
    finally:
        engine.dispose()
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_lbcr001_ac35_failed_seed_stores_nothing_and_can_be_repeated(tmp_path) -> None:
    engine = create_db_engine(f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}")
    try:
        event.listen(engine, "after_cursor_execute", fail_after_address_insert)
        with pytest.raises(RuntimeError, match="simulated failure"):
            init_db(engine)
        event.remove(engine, "after_cursor_execute", fail_after_address_insert)
        assert rows(engine, "customers") == rows(engine, "debit_cards") == []
        assert addresses(engine) == {}

        assert init_db(engine) is True
        assert addresses(engine) == {1: JORDAN_ADDRESS, 2: SAM_ADDRESS}
    finally:
        engine.dispose()


def test_lbcr001_ac45_upgrade_adds_the_seed_addresses(baseline_engine: Engine, caplog) -> None:
    init_db(baseline_engine)
    assert addresses(baseline_engine) == {1: JORDAN_ADDRESS, 2: SAM_ADDRESS}
    before = rows(baseline_engine, "mailing_addresses")

    init_db(baseline_engine)

    assert rows(baseline_engine, "mailing_addresses") == before
    assert [r for r in caplog.records if r.levelno >= logging.WARNING] == []


def test_lbcr001_ac45_existing_address_is_not_overwritten(baseline_engine: Engine) -> None:
    init_db(baseline_engine)
    with baseline_engine.begin() as connection:
        connection.exec_driver_sql(
            "UPDATE mailing_addresses SET line1 = '9 Sample Street', country = 'Examplestan'"
            " WHERE customer_id = 1"
        )
        connection.exec_driver_sql("DELETE FROM mailing_addresses WHERE customer_id = 2")

    init_db(baseline_engine)

    assert addresses(baseline_engine) == {
        1: ("9 Sample Street", "Apt 4B", "Lumenville", "ON", "Z1A 2B3", "Examplestan"),
        2: SAM_ADDRESS,
    }


def test_lbcr001_ac45_failed_address_backfill_can_be_repeated(baseline_engine: Engine) -> None:
    customers, cards = rows(baseline_engine, "customers"), rows(baseline_engine, "debit_cards")

    event.listen(baseline_engine, "after_cursor_execute", fail_after_address_insert)
    with pytest.raises(RuntimeError, match="simulated failure"):
        init_db(baseline_engine)
    event.remove(baseline_engine, "after_cursor_execute", fail_after_address_insert)
    assert addresses(baseline_engine) == {}

    init_db(baseline_engine)
    assert addresses(baseline_engine) == {1: JORDAN_ADDRESS, 2: SAM_ADDRESS}
    assert rows(baseline_engine, "customers") == customers
    assert rows(baseline_engine, "debit_cards") == cards


def test_lbcr001_ac50_customer_without_known_address_is_reported_not_invented(
    baseline_engine: Engine, caplog
) -> None:
    with baseline_engine.begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO customers VALUES"
            f" (7, '{UNLISTED_CUSTOMER_ID}', 'Morgan Vale', 'morgan.vale@example.com',"
            " '2022-02-02')"
        )
    customers = rows(baseline_engine, "customers")

    stored = []
    for _run in range(2):
        caplog.clear()
        assert init_db(baseline_engine) is False

        assert rows(baseline_engine, "customers") == customers
        assert addresses(baseline_engine) == {1: JORDAN_ADDRESS, 2: SAM_ADDRESS}
        stored.append(rows(baseline_engine, "mailing_addresses"))
        (warning,) = [r for r in caplog.records if r.levelno >= logging.WARNING]
        assert warning.levelno == logging.WARNING
        assert warning.getMessage().endswith(f": {UNLISTED_CUSTOMER_ID}")
        assert "Morgan" not in caplog.text and "morgan.vale" not in caplog.text
    assert stored[0] == stored[1]
