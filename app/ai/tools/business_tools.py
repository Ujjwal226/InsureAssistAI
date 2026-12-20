import logging
from typing import Any, Literal, Optional
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.ai.retrieval.hybrid_retriever import HybridRetriever
from app.schemas.escalation import EscalationCreate
from app.services.claim_service import ClaimService
from app.services.customer_service import CustomerService
from app.services.document_service import DocumentService
from app.services.escalation_service import EscalationService
from app.services.policy_service import PolicyService


class CustomerIdInput(BaseModel):
    customer_id: UUID = Field(..., description="UUID of the customer.")


class PolicyIdInput(BaseModel):
    policy_id: UUID = Field(..., description="UUID of the policy.")


class ClaimIdInput(BaseModel):
    claim_id: UUID = Field(..., description="UUID of the claim.")


class SearchPolicyDocumentsInput(BaseModel):
    question: str = Field(..., min_length=3, max_length=2000, description="Natural-language policy question.")
    policy_id: UUID = Field(..., description="UUID of the policy to search within.")
    version: Optional[int] = Field(default=None, ge=1, description="Optional policy document version.")
    top_k: int = Field(default=5, ge=1, le=20, description="Maximum number of chunks to retrieve.")


class CreateEscalationInput(BaseModel):
    claim_id: UUID = Field(..., description="UUID of the claim to escalate.")
    reason: str = Field(..., min_length=3, description="Concise reason for escalation.")
    description: Optional[str] = Field(default=None, description="Additional context or evidence references.")
    priority: Literal["low", "medium", "high", "critical"] = Field(default="medium")


def _parse_input(schema_cls: type[BaseModel], **kwargs: Any) -> tuple[Optional[BaseModel], Optional[dict[str, Any]]]:
    try:
        return schema_cls(**kwargs), None
    except ValidationError as exc:
        return None, {
            "found": False,
            "error": "validation_error",
            "detail": str(exc),
        }


def get_customer_details(db: Session, customer_id: str | UUID) -> dict[str, Any]:
    """Retrieve minimal, non-sensitive customer details by customer UUID."""
    parsed, err = _parse_input(CustomerIdInput, customer_id=customer_id)
    if err:
        return err
    try:
        customer = CustomerService(db).get_customer(parsed.customer_id)
        logger.info("tool=get_customer_details customer_id=%s status=ok", customer.id)
        return {
            "found": True,
            "customer_id": str(customer.id),
            "full_name": customer.full_name,
        }
    except HTTPException as exc:
        logger.info("tool=get_customer_details customer_id=%s status=not_found", parsed.customer_id)
        return {"found": False, "error": "not_found", "detail": exc.detail}


def get_policy_details(db: Session, policy_id: str | UUID) -> dict[str, Any]:
    """Retrieve policy details by policy UUID."""
    parsed, err = _parse_input(PolicyIdInput, policy_id=policy_id)
    if err:
        return err
    try:
        policy = PolicyService(db).get_policy(parsed.policy_id)
        logger.info("tool=get_policy_details policy_id=%s status=ok", policy.id)
        return {
            "found": True,
            "policy_id": str(policy.id),
            "customer_id": str(policy.customer_id),
            "policy_number": policy.policy_number,
            "policy_type": policy.policy_type,
            "status": policy.status,
            "coverage_amount": str(policy.coverage_amount),
            "deductible": str(policy.deductible),
            "start_date": policy.start_date.isoformat(),
            "end_date": policy.end_date.isoformat(),
        }
    except HTTPException as exc:
        logger.info("tool=get_policy_details policy_id=%s status=not_found", parsed.policy_id)
        return {"found": False, "error": "not_found", "detail": exc.detail}


def get_claim_details(db: Session, claim_id: str | UUID) -> dict[str, Any]:
    """Retrieve full claim details by claim UUID."""
    parsed, err = _parse_input(ClaimIdInput, claim_id=claim_id)
    if err:
        return err
    try:
        claim = ClaimService(db).get_claim(parsed.claim_id)
        return {
            "found": True,
            "claim_id": str(claim.id),
            "claim_number": claim.claim_number,
            "policy_id": str(claim.policy_id),
            "customer_id": str(claim.customer_id),
            "status": claim.status,
            "incident_date": claim.incident_date.isoformat(),
            "description": claim.description,
            "claimed_amount": str(claim.claimed_amount),
            "approved_amount": str(claim.approved_amount) if claim.approved_amount is not None else None,
            "ai_summary": claim.ai_summary,
        }
    except HTTPException as exc:
        return {"found": False, "error": "not_found", "detail": exc.detail}


def get_claim_status(db: Session, claim_id: str | UUID) -> dict[str, Any]:
    """Retrieve the current status of a claim by claim UUID."""
    parsed, err = _parse_input(ClaimIdInput, claim_id=claim_id)
    if err:
        return err
    try:
        claim = ClaimService(db).get_claim(parsed.claim_id)
        return {
            "found": True,
            "claim_id": str(claim.id),
            "claim_number": claim.claim_number,
            "status": claim.status,
        }
    except HTTPException as exc:
        return {"found": False, "error": "not_found", "detail": exc.detail}


def get_required_documents(db: Session, claim_id: str | UUID) -> dict[str, Any]:
    """Retrieve deterministically required document types for a claim based on its policy type."""
    parsed, err = _parse_input(ClaimIdInput, claim_id=claim_id)
    if err:
        return err
    try:
        summary = DocumentService(db).get_claim_documents_summary(parsed.claim_id)
        return {
            "found": True,
            "claim_id": str(summary.claim_id),
            "policy_type": summary.policy_type,
            "required_documents": summary.required_documents,
        }
    except HTTPException as exc:
        return {"found": False, "error": "not_found", "detail": exc.detail}


def get_submitted_documents(db: Session, claim_id: str | UUID) -> dict[str, Any]:
    """Retrieve all documents submitted for a claim."""
    parsed, err = _parse_input(ClaimIdInput, claim_id=claim_id)
    if err:
        return err
    try:
        summary = DocumentService(db).get_claim_documents_summary(parsed.claim_id)
        return {
            "found": True,
            "claim_id": str(summary.claim_id),
            "submitted_documents": [
                {
                    "id": str(doc.id),
                    "document_type": doc.document_type,
                    "file_name": doc.file_name,
                    "uploaded_at": doc.uploaded_at.isoformat(),
                }
                for doc in summary.submitted_documents
            ],
        }
    except HTTPException as exc:
        return {"found": False, "error": "not_found", "detail": exc.detail}


def get_missing_documents(db: Session, claim_id: str | UUID) -> dict[str, Any]:
    """Deterministically calculate missing documents and completion percentage for a claim."""
    parsed, err = _parse_input(ClaimIdInput, claim_id=claim_id)
    if err:
        return err
    try:
        from app.services.document_service import REQUIRED_DOCUMENTS_BY_POLICY_TYPE

        summary = DocumentService(db).get_claim_documents_summary(parsed.claim_id)
        if summary.policy_type not in REQUIRED_DOCUMENTS_BY_POLICY_TYPE or len(summary.required_documents) == 0:
            return {
                "found": True,
                "claim_id": str(summary.claim_id),
                "policy_type": summary.policy_type,
                "required_documents": [],
                "submitted_documents": [doc.document_type for doc in summary.submitted_documents],
                "missing_documents": [],
                "completion_percentage": None,
                "document_status": "undetermined",
                "detail": f"Document requirements could not be determined for policy type '{summary.policy_type}'.",
            }

        total_required = len(summary.required_documents)
        missing_count = len(summary.missing_documents)
        completed_count = max(0, total_required - missing_count)
        completion_pct = round((completed_count / total_required) * 100.0, 2)

        return {
            "found": True,
            "claim_id": str(summary.claim_id),
            "policy_type": summary.policy_type,
            "required_documents": summary.required_documents,
            "submitted_documents": [doc.document_type for doc in summary.submitted_documents],
            "missing_documents": summary.missing_documents,
            "completion_percentage": completion_pct,
            "document_status": "complete" if missing_count == 0 else "incomplete",
        }
    except HTTPException as exc:
        return {"found": False, "error": "not_found", "detail": exc.detail}


def search_policy_documents(
    question: str,
    policy_id: str | UUID,
    version: Optional[int] = None,
    top_k: int = 5,
    retriever: Optional[HybridRetriever] = None,
    db: Optional[Session] = None,
    user_id: Optional[UUID] = None,
) -> dict[str, Any]:
    """Search policy documents using hybrid retrieval, strictly scoped to policy_id."""
    parsed, err = _parse_input(
        SearchPolicyDocumentsInput,
        question=question,
        policy_id=policy_id,
        version=version,
        top_k=top_k,
    )
    if err:
        return err

    if user_id is not None and db is not None:
        try:
            PolicyService(db).get_policy(parsed.policy_id, user_id=user_id)
        except Exception:
            return {"found": False, "error": f"Policy '{parsed.policy_id}' not found."}

    active_retriever = retriever or HybridRetriever()
    chunks = active_retriever.retrieve(
        query=parsed.question,
        top_k=parsed.top_k,
        policy_id=str(parsed.policy_id),
        version=parsed.version,
    )

    if not chunks:
        return {
            "found": False,
            "policy_id": str(parsed.policy_id),
            "sufficient_evidence": False,
            "message": "Insufficient evidence found in the policy documents for this query.",
            "results": [],
        }

    results = []
    for chunk in chunks:
        meta = chunk["metadata"]
        results.append(
            {
                "chunk_id": str(chunk["chunk_id"]),
                "text": chunk["text"],
                "score": float(chunk.get("rrf_score", chunk.get("score", 0.0))),
                "source_document": str(meta.get("source_document", "unknown")),
                "page_number": int(meta.get("page_number", 0)),
                "section": str(meta.get("section", "General")),
                "document_version": int(meta.get("version", 1)),
                "policy_id": str(meta.get("policy_id", "")),
            }
        )

    return {
        "found": True,
        "policy_id": str(parsed.policy_id),
        "sufficient_evidence": True,
        "results": results,
    }


def validate_claim_ownership(db: Session, claim_id: str | UUID) -> dict[str, Any]:
    """
    Validate claim -> policy -> customer ownership chain:
    1. Claim exists
    2. Policy referenced by claim.policy_id exists
    3. policy.customer_id == claim.customer_id
    """
    parsed, err = _parse_input(ClaimIdInput, claim_id=claim_id)
    if err:
        return {"valid": False, "error": err["error"], "detail": err["detail"]}

    try:
        claim = ClaimService(db).get_claim(parsed.claim_id)
    except HTTPException as exc:
        logger.warning("ownership_check claim_id=%s status=claim_not_found", parsed.claim_id)
        return {"valid": False, "error": "claim_not_found", "detail": exc.detail}

    try:
        policy = PolicyService(db).get_policy(claim.policy_id)
    except HTTPException as exc:
        logger.warning("ownership_check claim_id=%s policy_id=%s status=policy_not_found", claim.id, claim.policy_id)
        return {"valid": False, "error": "policy_not_found", "detail": exc.detail}

    if policy.customer_id != claim.customer_id:
        logger.warning("ownership_check claim_id=%s status=ownership_mismatch", claim.id)
        return {
            "valid": False,
            "error": "ownership_mismatch",
            "detail": "Claim customer does not match the owner of the referenced policy.",
        }

    logger.info("ownership_check claim_id=%s policy_id=%s status=valid", claim.id, policy.id)
    return {
        "valid": True,
        "claim_id": str(claim.id),
        "policy_id": str(policy.id),
        "customer_id": str(claim.customer_id),
    }


def investigate_claim_policy_documents(
    db: Session,
    claim_id: str | UUID,
    question: str,
    version: Optional[int] = None,
    top_k: int = 5,
    retriever: Optional[HybridRetriever] = None,
) -> dict[str, Any]:
    """
    Investigate policy documents for a claim by deriving policy_id strictly
    from the validated claim record (never trusting an external policy_id).
    """
    ownership = validate_claim_ownership(db, claim_id)
    if not ownership["valid"]:
        return {
            "found": False,
            "error": ownership["error"],
            "detail": ownership["detail"],
            "results": [],
        }

    return search_policy_documents(
        question=question,
        policy_id=ownership["policy_id"],
        version=version,
        top_k=top_k,
        retriever=retriever,
    )


def create_claim_escalation(
    db: Session,
    claim_id: str | UUID,
    reason: str,
    description: Optional[str] = None,
    priority: str = "medium",
    user_id: Optional[UUID] = None,
) -> dict[str, Any]:
    """Create a claim escalation record without modifying claim status."""
    parsed, err = _parse_input(
        CreateEscalationInput,
        claim_id=claim_id,
        reason=reason,
        description=description,
        priority=priority,
    )
    if err:
        return err

    if user_id is not None:
        try:
            ClaimService(db).get_claim(parsed.claim_id, user_id=user_id)
        except Exception:
            return {"created": False, "error": f"Claim '{parsed.claim_id}' not found."}

    full_reason = parsed.reason if not parsed.description else f"{parsed.reason} | {parsed.description}"
    try:
        escalation = EscalationService(db).create_escalation(
            EscalationCreate(
                claim_id=parsed.claim_id,
                reason=full_reason,
                priority=parsed.priority,
                status="open",
            )
        )
        return {
            "created": True,
            "escalation_id": str(escalation.id),
            "claim_id": str(escalation.claim_id),
            "reason": escalation.reason,
            "priority": escalation.priority,
            "status": escalation.status,
            "created_at": escalation.created_at.isoformat(),
        }
    except HTTPException as exc:
        return {"created": False, "error": "not_found", "detail": exc.detail}
