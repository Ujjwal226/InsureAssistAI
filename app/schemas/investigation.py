from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field

InvestigationStatus = Literal[
    "completed",
    "needs_human_review",
    "insufficient_evidence",
    "failed",
]


class ClaimInvestigationRequest(BaseModel):
    question: str = Field(
        ...,
        min_length=3,
        max_length=2000,
        description="Investigation question for the AI claims assistant.",
    )


class LLMAnalysisOutput(BaseModel):
    relevant_policy_clauses: list[str] = Field(default_factory=list)
    coverage_considerations: list[str] = Field(default_factory=list)
    applicable_exclusions: list[str] = Field(default_factory=list)
    inconsistencies: list[str] = Field(default_factory=list)
    potential_concerns: list[str] = Field(default_factory=list)
    recommended_next_actions: list[str] = Field(default_factory=list)
    requires_human_review: bool = False
    uncertainty_notes: list[str] = Field(default_factory=list)


class InvestigationCitation(BaseModel):
    source_document: str
    page_number: int
    policy_id: str
    section: str
    document_version: int
    chunk_id: str


class InvestigationEvidenceItem(BaseModel):
    chunk_id: str
    text: str
    score: float
    source_document: str
    page_number: int
    section: str


class ClaimInvestigationReport(BaseModel):
    investigation_id: UUID
    claim_id: str
    claim_number: Optional[str] = None
    investigation_status: InvestigationStatus
    claim_status: Optional[str] = None
    customer_summary: Optional[dict[str, Any]] = None
    policy_summary: Optional[dict[str, Any]] = None
    claim_summary: Optional[dict[str, Any]] = None
    required_documents: list[str] = Field(default_factory=list)
    submitted_documents: list[str] = Field(default_factory=list)
    missing_documents: list[str] = Field(default_factory=list)
    document_completion_percentage: Optional[float] = None
    relevant_policy_evidence: list[InvestigationEvidenceItem] = Field(default_factory=list)
    citations: list[InvestigationCitation] = Field(default_factory=list)
    verified_facts: list[str] = Field(default_factory=list)
    ai_analysis: Optional[LLMAnalysisOutput] = None
    potential_concerns: list[str] = Field(default_factory=list)
    recommended_next_actions: list[str] = Field(default_factory=list)
    human_review_required: bool = False
    escalation_created: bool = False
    escalation_id: Optional[str] = None
    limitations: list[str] = Field(default_factory=list)
