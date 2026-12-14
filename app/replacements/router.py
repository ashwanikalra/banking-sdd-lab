from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.cards import service as card_service
from app.core.database import get_db
from app.core.identity import get_authenticated_customer_id
from app.replacements import service
from app.replacements.schemas import (
    ReplacementConfirmation,
    ReplacementEligibility,
    ReplacementOptions,
    ReplacementSubmission,
)

router = APIRouter(prefix="/api/v1/customers/{customer_id}/cards/{card_id}", tags=["replacements"])

DbSession = Annotated[Session, Depends(get_db)]
AuthenticatedId = Annotated[str, Depends(get_authenticated_customer_id)]


def require_own_card(
    customer_id: str, card_id: str, db: DbSession, authenticated_id: AuthenticatedId
) -> None:
    """Check ownership before FastAPI reports an invalid body.

    As a dependency this runs first, so an invalid body for a card that is not the
    caller's gives the same 404 as a valid one.
    """
    card_service.get_card(db, authenticated_id, customer_id, card_id)


@router.get("/replacement-eligibility", response_model=ReplacementEligibility)
def get_replacement_eligibility(
    customer_id: str, card_id: str, db: DbSession, authenticated_id: AuthenticatedId
) -> ReplacementEligibility:
    return ReplacementEligibility.from_eligibility(
        service.get_eligibility(db, authenticated_id, customer_id, card_id)
    )


@router.get("/replacement-options", response_model=ReplacementOptions)
def get_replacement_options(
    customer_id: str, card_id: str, db: DbSession, authenticated_id: AuthenticatedId
) -> ReplacementOptions:
    return ReplacementOptions.from_eligibility(
        service.require_eligible(db, authenticated_id, customer_id, card_id)
    )


@router.post(
    "/replacement-requests",
    response_model=ReplacementConfirmation,
    status_code=201,
    dependencies=[Depends(require_own_card)],
)
def submit_replacement_request(
    customer_id: str,
    card_id: str,
    submission: ReplacementSubmission,
    db: DbSession,
    authenticated_id: AuthenticatedId,
) -> ReplacementConfirmation:
    return ReplacementConfirmation.from_submission(
        service.submit_request(db, authenticated_id, customer_id, card_id, submission.reason)
    )
