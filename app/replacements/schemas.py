from datetime import datetime

from pydantic import BaseModel, StrictBool, field_validator

from app.cards.models import CardStatus, DebitCard
from app.cards.schemas import CardResponse
from app.customers.models import MailingAddress
from app.replacements.models import (
    ReplacementReason,
    ReplacementRequest,
    ReplacementRequestStatus,
)
from app.replacements.service import (
    CARD_EFFECTS,
    DELIVERY_MAX_BUSINESS_DAYS,
    DELIVERY_MIN_BUSINESS_DAYS,
    FEE_CENTS,
    FEE_CURRENCY,
    CardEffect,
    Eligibility,
    Submission,
    UnavailableCause,
    submitted_at_utc,
)


class ActiveRequest(BaseModel):
    reference: str
    reason: ReplacementReason
    submitted_at: datetime

    @classmethod
    def from_model(cls, request: ReplacementRequest) -> "ActiveRequest":
        return cls(
            reference=request.reference,
            reason=request.reason,
            submitted_at=submitted_at_utc(request),
        )


class ReplacementEligibility(BaseModel):
    eligible: bool
    unavailable_cause: UnavailableCause | None
    active_request: ActiveRequest | None

    @classmethod
    def from_eligibility(cls, eligibility: Eligibility) -> "ReplacementEligibility":
        request = eligibility.active_request
        return cls(
            eligible=eligibility.unavailable_cause is None,
            unavailable_cause=eligibility.unavailable_cause,
            active_request=ActiveRequest.from_model(request) if request else None,
        )


class Fee(BaseModel):
    amount: str
    currency: str

    @classmethod
    def from_cents(cls, cents: int, currency: str) -> "Fee":
        return cls(amount=f"{cents // 100}.{cents % 100:02d}", currency=currency)


class DeliveryEstimate(BaseModel):
    min_business_days: int = DELIVERY_MIN_BUSINESS_DAYS
    max_business_days: int = DELIVERY_MAX_BUSINESS_DAYS


class CardToReplace(BaseModel):
    card_id: str
    product_name: str
    masked_number: str
    last_four: str
    status: CardStatus

    @classmethod
    def from_model(cls, card: DebitCard) -> "CardToReplace":
        details = CardResponse.from_model(card)
        return cls(
            card_id=details.card_id,
            product_name=details.product_name,
            masked_number=details.masked_number,
            last_four=details.last_four,
            status=details.status,
        )


class ReasonOption(BaseModel):
    reason: ReplacementReason
    fee: Fee
    card_effect: CardEffect


class RegisteredAddress(BaseModel):
    line1: str
    line2: str | None
    city: str
    province: str
    postal_code: str
    country: str

    @classmethod
    def from_model(cls, address: MailingAddress) -> "RegisteredAddress":
        return cls(
            line1=address.line1,
            line2=address.line2,
            city=address.city,
            province=address.province,
            postal_code=address.postal_code,
            country=address.country,
        )


class ReplacementOptions(BaseModel):
    card: CardToReplace
    reasons: list[ReasonOption]
    mailing_address: RegisteredAddress
    delivery_estimate: DeliveryEstimate

    @classmethod
    def from_eligibility(cls, eligibility: Eligibility) -> "ReplacementOptions":
        return cls(
            card=CardToReplace.from_model(eligibility.card),
            reasons=[
                ReasonOption(
                    reason=reason,
                    fee=Fee.from_cents(FEE_CENTS[reason], FEE_CURRENCY),
                    card_effect=CARD_EFFECTS[reason],
                )
                for reason in ReplacementReason
            ],
            mailing_address=RegisteredAddress.from_model(eligibility.mailing_address),
            delivery_estimate=DeliveryEstimate(),
        )


class ReplacementSubmission(BaseModel):
    """Unknown fields, such as an address, are ignored."""

    reason: ReplacementReason
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def _must_be_confirmed(cls, value: bool) -> bool:
        if not value:
            raise ValueError("The fee and the mailing address must be confirmed.")
        return value


class ReplacementConfirmation(BaseModel):
    reference: str
    status: ReplacementRequestStatus
    reason: ReplacementReason
    submitted_at: datetime
    fee: Fee
    card_status: CardStatus
    delivery_estimate: DeliveryEstimate

    @classmethod
    def from_submission(cls, submission: Submission) -> "ReplacementConfirmation":
        return cls(
            reference=submission.reference,
            status=submission.status,
            reason=submission.reason,
            submitted_at=submission.submitted_at,
            fee=Fee.from_cents(submission.fee_cents, submission.fee_currency),
            card_status=submission.card_status,
            delivery_estimate=DeliveryEstimate(),
        )
