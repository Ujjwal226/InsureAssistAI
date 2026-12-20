from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.claim_document import ClaimDocument
from app.repositories.claim_repository import ClaimRepository
from app.repositories.document_repository import DocumentRepository
from app.repositories.policy_repository import PolicyRepository
from app.schemas.claim_document import (
    ClaimDocumentCreate,
    ClaimDocumentResponse,
    ClaimDocumentsSummaryResponse,
)

REQUIRED_DOCUMENTS_BY_POLICY_TYPE: dict[str, list[str]] = {
    "motor": ["police_report", "repair_estimate", "driver_license", "damage_photo"],
    "health": ["medical_bill", "discharge_summary", "prescription", "diagnostic_report"],
    "home": ["incident_report", "repair_estimate", "damage_photo"],
    "life": ["death_certificate", "claim_form", "identity_proof"],
}
DEFAULT_REQUIRED_DOCUMENTS = ["claim_form", "identity_proof"]


class DocumentService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = DocumentRepository(db)
        self.claim_repo = ClaimRepository(db)
        self.policy_repo = PolicyRepository(db)

    def submit_document(
        self,
        claim_id: UUID,
        payload: ClaimDocumentCreate,
        user_id: Optional[UUID] = None,
    ) -> ClaimDocument:
        claim = self.claim_repo.get_by_id(claim_id, user_id=user_id)
        if claim is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Claim '{claim_id}' not found.",
            )

        document = ClaimDocument(claim_id=claim_id, **payload.model_dump())
        created = self.repo.create(document)
        self.db.commit()
        self.db.refresh(created)
        return created

    def get_claim_documents_summary(
        self, claim_id: UUID, user_id: Optional[UUID] = None
    ) -> ClaimDocumentsSummaryResponse:
        claim = self.claim_repo.get_by_id(claim_id, user_id=user_id)
        if claim is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Claim '{claim_id}' not found.",
            )

        policy = self.policy_repo.get_by_id(claim.policy_id)
        policy_type = policy.policy_type if policy is not None else "unknown"
        required = REQUIRED_DOCUMENTS_BY_POLICY_TYPE.get(
            policy_type,
            DEFAULT_REQUIRED_DOCUMENTS,
        )

        submitted = self.repo.list_by_claim_id(claim_id)
        submitted_types = {doc.document_type for doc in submitted}
        missing = [doc_type for doc_type in required if doc_type not in submitted_types]

        return ClaimDocumentsSummaryResponse(
            claim_id=claim_id,
            policy_type=policy_type,
            required_documents=required,
            submitted_documents=[ClaimDocumentResponse.model_validate(d) for d in submitted],
            missing_documents=missing,
        )
