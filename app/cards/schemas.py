from pydantic import BaseModel

from app.cards.models import CardAction, CardStatus, DebitCard
from app.cards.service import available_actions


class CardResponse(BaseModel):
    card_id: str
    product_name: str
    masked_number: str
    last_four: str
    status: CardStatus
    expiry_month: int
    expiry_year: int
    available_actions: list[CardAction]

    @classmethod
    def from_model(cls, card: DebitCard) -> "CardResponse":
        return cls(
            card_id=card.public_id,
            product_name=card.product_name,
            masked_number=f"**** **** **** {card.last_four}",
            last_four=card.last_four,
            status=card.status,
            expiry_month=card.expiry_month,
            expiry_year=card.expiry_year,
            available_actions=available_actions(card.status),
        )


class CardListResponse(BaseModel):
    cards: list[CardResponse]
