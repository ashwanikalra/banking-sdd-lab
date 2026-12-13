from enum import StrEnum

from sqlalchemy import CheckConstraint, Enum, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class CardStatus(StrEnum):
    ACTIVE = "ACTIVE"
    BLOCKED = "BLOCKED"
    INACTIVE = "INACTIVE"
    REPLACED = "REPLACED"


class CardAction(StrEnum):
    BLOCK = "BLOCK"
    UNBLOCK = "UNBLOCK"


class DebitCard(Base):
    __tablename__ = "debit_cards"
    __table_args__ = (
        CheckConstraint(
            "length(last_four) = 4 AND last_four GLOB '[0-9][0-9][0-9][0-9]'",
            name="ck_debit_cards_last_four",
        ),
        CheckConstraint("expiry_month BETWEEN 1 AND 12", name="ck_debit_cards_expiry_month"),
        CheckConstraint("expiry_year BETWEEN 1000 AND 9999", name="ck_debit_cards_expiry_year"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_four: Mapped[str] = mapped_column(String(4), nullable=False)
    expiry_month: Mapped[int] = mapped_column(Integer, nullable=False)
    expiry_year: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[CardStatus] = mapped_column(
        Enum(
            CardStatus,
            native_enum=False,
            create_constraint=True,
            length=10,
            name="ck_debit_cards_status",
        ),
        nullable=False,
    )
