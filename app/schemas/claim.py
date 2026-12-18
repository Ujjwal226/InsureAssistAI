from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

ClaimStatus = Literal[
    "submitted",
    "under_review",
    "approved",
    "rejected",
    "escalated",
    "settled",
]


class ClaimBase(BaseModel):
    claim_number: str = Field(..., min_length=1, max_length=100)
    policy_id: UUID
    customer_id: UUID
    incident_date: date
    description: str = Field(..., min_length=1)
    claimed_amount: Decimal = Field(..., ge=0, max_digits=12, decimal_places=2)


class ClaimCreate(ClaimBase):
    pass


class ClaimUpdate(BaseModel):
    description: Optional[str] = Field(default=None, min_length=1)
    claimed_amount: Optional[Decimal] = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    approved_amount: Optional[Decimal] = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    ai_summary: Optional[str] = None


class ClaimStatusUpdate(BaseModel):
    status: ClaimStatus
    approved_amount: Optional[Decimal] = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    ai_summary: Optional[str] = None


class ClaimResponse(ClaimBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: str
    approved_amount: Optional[Decimal] = None
    ai_summary: Optional[str] = None
    created_at: datetime
    updated_at: datetime
