from datetime import date

from pydantic import BaseModel

from app.customers.models import Customer


class CustomerResponse(BaseModel):
    customer_id: str
    full_name: str
    email: str
    customer_since: date

    @classmethod
    def from_model(cls, customer: Customer) -> "CustomerResponse":
        return cls(
            customer_id=customer.public_id,
            full_name=customer.full_name,
            email=customer.email,
            customer_since=customer.customer_since,
        )
