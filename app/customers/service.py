"""Customer business logic, including the ownership check for customer paths."""

from sqlalchemy.orm import Session

from app.core.errors import DomainError, NotAuthenticatedError
from app.customers import repository
from app.customers.models import Customer


class CustomerNotFoundError(DomainError):
    status_code = 404
    code = "CUSTOMER_NOT_FOUND"
    message = "Customer not found."


def get_authenticated_customer(db: Session, authenticated_id: str) -> Customer:
    """Resolve the authenticated identity to an existing customer."""
    customer = repository.get_by_public_id(db, authenticated_id)
    if customer is None:
        raise NotAuthenticatedError()
    return customer


def get_owned_customer(db: Session, authenticated_id: str, customer_id: str) -> Customer:
    """Return the requested customer only if it is the authenticated customer.

    Unknown customers and other customers produce the same error, so the
    existence of other customers is not revealed (standard C3).
    """
    customer = get_authenticated_customer(db, authenticated_id)
    if customer.public_id != customer_id:
        raise CustomerNotFoundError()
    return customer
