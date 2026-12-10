from sqlalchemy import select
from sqlalchemy.orm import Session

from app.customers.models import Customer


def get_by_public_id(db: Session, public_id: str) -> Customer | None:
    return db.scalars(select(Customer).where(Customer.public_id == public_id)).one_or_none()
