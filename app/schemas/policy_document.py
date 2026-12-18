from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class PolicyDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    policy_id: UUID
    file_name: str
    file_hash: str
    mime_type: str
    file_size: int
    version: int
    status: str
    page_count: int
    chunk_count: int
    storage_backend: Optional[str] = None
    storage_key: Optional[str] = None
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class PolicyDocumentStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    status: str
    page_count: int
    chunk_count: int
    storage_backend: Optional[str] = None
    storage_key: Optional[str] = None
    error_message: Optional[str] = None


class PolicyQueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000)
    policy_id: Optional[UUID] = None
    version: Optional[int] = Field(default=None, ge=1)
    top_k: int = Field(default=5, ge=1, le=20)


class CitationItem(BaseModel):
    source_document: str
    page_number: int
    policy_id: str
    section: str
    document_version: int
    chunk_id: str


class RetrievedEvidenceItem(BaseModel):
    chunk_id: str
    text: str
    score: float
    source_document: str
    page_number: int
    section: str


class PolicyQueryResponse(BaseModel):
    answer: str
    policy_id: Optional[str] = None
    citations: list[CitationItem]
    retrieved_evidence: list[RetrievedEvidenceItem]
