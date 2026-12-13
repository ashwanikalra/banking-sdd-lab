"""Unit tests for the services that support debit-card replacement (spec LB-CR-001)."""

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import NotAuthenticatedError
from app.customers import service as customer_service
from app.customers.models import MailingAddress
from app.customers.service import CustomerNotFoundError
from tests.conftest import JORDAN_ID, SAM_ID, UNKNOWN_ID


@pytest.mark.parametrize(
    ("customer_id", "line1", "line2"),
    [(JORDAN_ID, "12 Harbour Lane", "Apt 4B"), (SAM_ID, "48 Orchard Road", None)],
)
def test_lbcr001_customer_gets_their_own_mailing_address(
    db: Session, customer_id: str, line1: str, line2: str | None
) -> None:
    address = customer_service.get_owned_mailing_address(db, customer_id, customer_id)
    assert (address.line1, address.line2) == (line1, line2)


def test_lbcr001_ac49_customer_without_an_address_gets_none(db: Session) -> None:
    jordan = customer_service.get_owned_customer(db, JORDAN_ID, JORDAN_ID)
    db.execute(delete(MailingAddress).where(MailingAddress.customer_id == jordan.id))
    db.commit()

    assert customer_service.get_owned_mailing_address(db, JORDAN_ID, JORDAN_ID) is None
    assert customer_service.get_owned_mailing_address(db, SAM_ID, SAM_ID) is not None


@pytest.mark.parametrize("customer_id", [SAM_ID, UNKNOWN_ID])
def test_lbcr001_another_customers_address_is_refused(db: Session, customer_id: str) -> None:
    with pytest.raises(CustomerNotFoundError):
        customer_service.get_owned_mailing_address(db, JORDAN_ID, customer_id)


def test_lbcr001_address_requires_a_known_identity(db: Session) -> None:
    with pytest.raises(NotAuthenticatedError):
        customer_service.get_owned_mailing_address(db, UNKNOWN_ID, UNKNOWN_ID)


def test_lbcr001_second_address_is_rejected_without_exposing_it(db: Session) -> None:
    """A customer has at most one address, and database errors, which are logged, omit values."""
    jordan = customer_service.get_owned_customer(db, JORDAN_ID, JORDAN_ID)
    db.add(
        MailingAddress(
            customer_id=jordan.id,
            line1="9 Sample Street",
            city="Lumenville",
            province="ON",
            postal_code="Z9Z 9Z9",
            country="Canada",
        )
    )
    with pytest.raises(IntegrityError) as exc_info:
        db.commit()
    assert "mailing_addresses.customer_id" in str(exc_info.value)
    assert "Sample Street" not in str(exc_info.value)
    assert "Z9Z" not in str(exc_info.value)
