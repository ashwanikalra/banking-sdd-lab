from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.cards import service
from app.cards.models import CardAction
from app.cards.schemas import CardListResponse, CardResponse
from app.core.database import get_db
from app.core.identity import get_authenticated_customer_id

router = APIRouter(prefix="/api/v1/customers/{customer_id}/cards", tags=["cards"])

DbSession = Annotated[Session, Depends(get_db)]
AuthenticatedId = Annotated[str, Depends(get_authenticated_customer_id)]


@router.get("", response_model=CardListResponse)
def list_cards(
    customer_id: str, db: DbSession, authenticated_id: AuthenticatedId
) -> CardListResponse:
    cards = service.list_cards(db, authenticated_id, customer_id)
    return CardListResponse(cards=[CardResponse.from_model(card) for card in cards])


@router.get("/{card_id}", response_model=CardResponse)
def get_card(
    customer_id: str, card_id: str, db: DbSession, authenticated_id: AuthenticatedId
) -> CardResponse:
    return CardResponse.from_model(service.get_card(db, authenticated_id, customer_id, card_id))


@router.post("/{card_id}/block", response_model=CardResponse)
def block_card(
    customer_id: str, card_id: str, db: DbSession, authenticated_id: AuthenticatedId
) -> CardResponse:
    card = service.change_status(db, authenticated_id, customer_id, card_id, CardAction.BLOCK)
    return CardResponse.from_model(card)


@router.post("/{card_id}/unblock", response_model=CardResponse)
def unblock_card(
    customer_id: str, card_id: str, db: DbSession, authenticated_id: AuthenticatedId
) -> CardResponse:
    card = service.change_status(db, authenticated_id, customer_id, card_id, CardAction.UNBLOCK)
    return CardResponse.from_model(card)
