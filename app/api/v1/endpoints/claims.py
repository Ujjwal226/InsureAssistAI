from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.ai.graph.investigation_graph import build_investigation_graph
from app.core.database import get_db
from app.models.audit_log import AuditLog
from app.schemas.claim import ClaimCreate, ClaimResponse, ClaimStatusUpdate
from app.schemas.claim_document import (
    ClaimDocumentCreate,
    ClaimDocumentResponse,
    ClaimDocumentsSummaryResponse,
)
from app.schemas.investigation import ClaimInvestigationReport, ClaimInvestigationRequest
from app.services.claim_service import ClaimService
from app.services.document_service import DocumentService

router = APIRouter(prefix="/claims", tags=["Claims"])


@router.post("", response_model=ClaimResponse, status_code=status.HTTP_201_CREATED)
def create_claim(
    payload: ClaimCreate,
    db: Session = Depends(get_db),
):
    return ClaimService(db).create_claim(payload)


@router.get("", response_model=list[ClaimResponse])
def list_claims(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    customer_id: Optional[UUID] = Query(default=None),
    policy_id: Optional[UUID] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
):
    return ClaimService(db).list_claims(
        skip=skip,
        limit=limit,
        customer_id=customer_id,
        policy_id=policy_id,
        status_filter=status_filter,
    )


@router.get("/{id}", response_model=ClaimResponse)
def get_claim(
    id: UUID,
    db: Session = Depends(get_db),
):
    return ClaimService(db).get_claim(id)


@router.patch("/{id}/status", response_model=ClaimResponse)
def update_claim_status(
    id: UUID,
    payload: ClaimStatusUpdate,
    db: Session = Depends(get_db),
):
    return ClaimService(db).update_claim_status(id, payload)


@router.post(
    "/{id}/documents",
    response_model=ClaimDocumentResponse,
    status_code=status.HTTP_201_CREATED,
    tags=["Claim Documents"],
)
def submit_claim_document(
    id: UUID,
    payload: ClaimDocumentCreate,
    db: Session = Depends(get_db),
):
    return DocumentService(db).submit_document(id, payload)


@router.get(
    "/{id}/documents",
    response_model=ClaimDocumentsSummaryResponse,
    tags=["Claim Documents"],
)
def get_claim_documents(
    id: UUID,
    db: Session = Depends(get_db),
):
    return DocumentService(db).get_claim_documents_summary(id)


@router.post(
    "/{claim_id}/investigate",
    response_model=ClaimInvestigationReport,
    tags=["Claim Investigation"],
)
def investigate_claim(
    claim_id: UUID,
    payload: ClaimInvestigationRequest,
    db: Session = Depends(get_db),
):
    graph = build_investigation_graph(db=db)
    result = graph.invoke(
        {
            "claim_id": str(claim_id),
            "question": payload.question,
        }
    )
    report_dict = result.get("report")
    if not report_dict:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Investigation failed to produce a report.",
        )

    if result.get("error_type") == "claim_not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Claim '{claim_id}' not found.",
        )

    if result.get("error_type") in ("policy_not_found", "ownership_mismatch"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=result.get("error_detail", "Invalid claim-policy-customer relationship."),
        )

    # Best-effort audit logging (never fails or duplicates escalations)
    try:
        audit = AuditLog(
            entity_type="claim",
            entity_id=claim_id,
            action="claim_investigation",
            actor="langgraph_investigation_agent",
            details={
                "investigation_id": report_dict["investigation_id"],
                "investigation_status": report_dict["investigation_status"],
                "escalation_created": report_dict["escalation_created"],
                "escalation_id": report_dict.get("escalation_id"),
            },
        )
        db.add(audit)
        db.commit()
    except Exception:
        db.rollback()

    return ClaimInvestigationReport(**report_dict)
