from sqlalchemy import select
from sqlalchemy.orm import Session

from app.customers.models import Customer, MailingAddress


def get_by_public_id(db: Session, public_id: str) -> Customer | None:
    return db.scalars(select(Customer).where(Customer.public_id == public_id)).one_or_none()


def get_mailing_address(db: Session, customer_id: int) -> MailingAddress | None:
    return db.scalars(
        select(MailingAddress).where(MailingAddress.customer_id == customer_id)
    ).one_or_none()
