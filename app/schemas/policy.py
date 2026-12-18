from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

PolicyStatus = Literal["active", "expired", "cancelled", "pending"]
PolicyType = Literal["motor", "health", "home", "life"]


class PolicyBase(BaseModel):
    customer_id: UUID
    policy_number: str = Field(..., min_length=1, max_length=100)
    policy_type: PolicyType
    status: PolicyStatus = "active"
    coverage_amount: Decimal = Field(..., ge=0, max_digits=12, decimal_places=2)
    deductible: Decimal = Field(default=Decimal("0.00"), ge=0, max_digits=12, decimal_places=2)
    premium: Decimal = Field(..., ge=0, max_digits=12, decimal_places=2)
    start_date: date
    end_date: date

    @model_validator(mode="after")
    def validate_dates(self) -> "PolicyBase":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be greater than or equal to start_date")
        return self


class PolicyCreate(PolicyBase):
    pass


class PolicyUpdate(BaseModel):
    policy_type: Optional[PolicyType] = None
    status: Optional[PolicyStatus] = None
    coverage_amount: Optional[Decimal] = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    deductible: Optional[Decimal] = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    premium: Optional[Decimal] = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    @model_validator(mode="after")
    def validate_dates(self) -> "PolicyUpdate":
        if self.start_date is not None and self.end_date is not None:
            if self.end_date < self.start_date:
                raise ValueError("end_date must be greater than or equal to start_date")
        return self


class PolicyResponse(PolicyBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime
