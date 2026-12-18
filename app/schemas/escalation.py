from datetime import datetime
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

EscalationPriority = Literal["low", "medium", "high", "critical"]
EscalationStatus = Literal["open", "in_progress", "resolved", "closed"]


class EscalationBase(BaseModel):
    claim_id: UUID
    reason: str = Field(..., min_length=1)
    priority: EscalationPriority = "medium"
    status: EscalationStatus = "open"
    assigned_to: Optional[str] = Field(default=None, max_length=255)
    resolution_notes: Optional[str] = None


class EscalationCreate(EscalationBase):
    pass


class EscalationUpdate(BaseModel):
    reason: Optional[str] = Field(default=None, min_length=1)
    priority: Optional[EscalationPriority] = None
    status: Optional[EscalationStatus] = None
    assigned_to: Optional[str] = Field(default=None, max_length=255)
    resolution_notes: Optional[str] = None
    resolved_at: Optional[datetime] = None


class EscalationResponse(EscalationBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    resolved_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
