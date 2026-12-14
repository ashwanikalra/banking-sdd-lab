from sqlalchemy import select
from sqlalchemy.orm import Session

from app.replacements.models import ReplacementRequest, ReplacementRequestStatus


def get_active_for_card(db: Session, card_id: int) -> ReplacementRequest | None:
    return db.scalars(
        select(ReplacementRequest).where(
            ReplacementRequest.card_id == card_id,
            ReplacementRequest.status == ReplacementRequestStatus.SUBMITTED,
        )
    ).one_or_none()


def add(db: Session, request: ReplacementRequest) -> None:
    """Insert the request without committing. A conflicting row raises ``IntegrityError``."""
    db.add(request)
    db.flush()
