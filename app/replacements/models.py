from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.cards.models import CardStatus
from app.core.database import Base


class ReplacementReason(StrEnum):
    LOST = "LOST"
    STOLEN = "STOLEN"
    DAMAGED = "DAMAGED"


class ReplacementRequestStatus(StrEnum):
    SUBMITTED = "SUBMITTED"


def _constrained_enum(enum_class: type[StrEnum], constraint_name: str) -> Enum:
    return Enum(
        enum_class,
        native_enum=False,
        create_constraint=True,
        length=10,
        name=constraint_name,
    )


class ReplacementRequest(Base):
    """A submitted replacement request. Rows are never changed or deleted by the portal."""

    __tablename__ = "replacement_requests"
    __table_args__ = (
        CheckConstraint("fee_cents >= 0", name="ck_replacement_requests_fee_cents"),
        # At most one active request per card, even for simultaneous submissions (BR-007).
        Index(
            "uq_replacement_requests_active_card",
            "card_id",
            unique=True,
            sqlite_where=text("status = 'SUBMITTED'"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reference: Mapped[str] = mapped_column(String(12), unique=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False)
    card_id: Mapped[int] = mapped_column(ForeignKey("debit_cards.id"), nullable=False)
    reason: Mapped[ReplacementReason] = mapped_column(
        _constrained_enum(ReplacementReason, "ck_replacement_requests_reason"), nullable=False
    )
    status: Mapped[ReplacementRequestStatus] = mapped_column(
        _constrained_enum(ReplacementRequestStatus, "ck_replacement_requests_status"),
        nullable=False,
    )
    fee_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    fee_currency: Mapped[str] = mapped_column(String(3), nullable=False)
    card_status_before: Mapped[CardStatus] = mapped_column(
        _constrained_enum(CardStatus, "ck_replacement_requests_card_status_before"),
        nullable=False,
    )
    card_status_after: Mapped[CardStatus] = mapped_column(
        _constrained_enum(CardStatus, "ck_replacement_requests_card_status_after"),
        nullable=False,
    )
    # Naive UTC, because SQLite does not store a time zone.
    submitted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
