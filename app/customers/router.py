from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.identity import get_authenticated_customer_id
from app.customers import service
from app.customers.schemas import CustomerResponse

router = APIRouter(prefix="/api/v1/customers", tags=["customers"])

DbSession = Annotated[Session, Depends(get_db)]
AuthenticatedId = Annotated[str, Depends(get_authenticated_customer_id)]


# Registered before "/{customer_id}" so that "me" is not treated as an ID.
@router.get("/me", response_model=CustomerResponse)
def get_current_customer(db: DbSession, authenticated_id: AuthenticatedId) -> CustomerResponse:
    return CustomerResponse.from_model(service.get_authenticated_customer(db, authenticated_id))


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: str, db: DbSession, authenticated_id: AuthenticatedId
) -> CustomerResponse:
    return CustomerResponse.from_model(
        service.get_owned_customer(db, authenticated_id, customer_id)
    )
