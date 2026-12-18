from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ClaimDocumentBase(BaseModel):
    file_name: str = Field(..., min_length=1, max_length=255)
    file_type: str = Field(..., min_length=1, max_length=100)
    file_path: str = Field(..., min_length=1, max_length=500)
    document_type: str = Field(..., min_length=1, max_length=100)
    extracted_text: Optional[str] = None


class ClaimDocumentCreate(ClaimDocumentBase):
    pass


class ClaimDocumentUpdate(BaseModel):
    file_name: Optional[str] = Field(default=None, min_length=1, max_length=255)
    file_type: Optional[str] = Field(default=None, min_length=1, max_length=100)
    file_path: Optional[str] = Field(default=None, min_length=1, max_length=500)
    document_type: Optional[str] = Field(default=None, min_length=1, max_length=100)
    extracted_text: Optional[str] = None


class ClaimDocumentResponse(ClaimDocumentBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    claim_id: UUID
    uploaded_at: datetime
    created_at: datetime
    updated_at: datetime


class ClaimDocumentsSummaryResponse(BaseModel):
    claim_id: UUID
    policy_type: str
    required_documents: list[str]
    submitted_documents: list[ClaimDocumentResponse]
    missing_documents: list[str]
