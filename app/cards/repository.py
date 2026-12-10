from collections.abc import Sequence

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.cards.models import CardStatus, DebitCard


def list_for_customer(db: Session, customer_id: int) -> Sequence[DebitCard]:
    return db.scalars(
        select(DebitCard).where(DebitCard.customer_id == customer_id).order_by(DebitCard.id)
    ).all()


def get_for_customer(db: Session, customer_id: int, public_id: str) -> DebitCard | None:
    return db.scalars(
        select(DebitCard).where(
            DebitCard.customer_id == customer_id, DebitCard.public_id == public_id
        )
    ).one_or_none()


def update_status_if_current(
    db: Session, card_id: int, expected: CardStatus, new: CardStatus
) -> bool:
    """Set the status only if it still equals ``expected``. Returns whether a row changed."""
    result = db.execute(
        update(DebitCard)
        .where(DebitCard.id == card_id, DebitCard.status == expected)
        .values(status=new)
    )
    return result.rowcount == 1
