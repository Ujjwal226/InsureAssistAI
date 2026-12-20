from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.escalation import Escalation
from app.repositories.claim_repository import ClaimRepository
from app.repositories.escalation_repository import EscalationRepository
from app.schemas.escalation import EscalationCreate


class EscalationService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = EscalationRepository(db)
        self.claim_repo = ClaimRepository(db)

    def create_escalation(self, payload: EscalationCreate) -> Escalation:
        claim = self.claim_repo.get_by_id(payload.claim_id)
        if claim is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Claim '{payload.claim_id}' not found.",
            )

        normalized_reason = " ".join(payload.reason.strip().split())
        existing = self.repo.get_unresolved_by_claim_and_reason(
            claim_id=payload.claim_id,
            reason=normalized_reason,
        )
        if existing is not None:
            return existing

        data = payload.model_dump()
        data["reason"] = normalized_reason
        escalation = Escalation(**data)
        try:
            created = self.repo.create(escalation)
            self.db.commit()
            self.db.refresh(created)
            return created
        except IntegrityError:
            self.db.rollback()
            existing_after_conflict = self.repo.get_unresolved_by_claim_and_reason(
                claim_id=payload.claim_id,
                reason=normalized_reason,
            )
            if existing_after_conflict is not None:
                return existing_after_conflict
            raise

    def list_escalations(
        self,
        skip: int = 0,
        limit: int = 100,
        claim_id: Optional[UUID] = None,
        status_filter: Optional[str] = None,
        user_id: Optional[UUID] = None,
    ) -> list[Escalation]:
        return self.repo.list_all(
            skip=skip,
            limit=limit,
            claim_id=claim_id,
            status=status_filter,
            user_id=user_id,
        )

    def get_escalation(
        self, escalation_id: UUID, user_id: Optional[UUID] = None
    ) -> Escalation:
        escalation = self.repo.get_by_id(escalation_id, user_id=user_id)
        if escalation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Escalation '{escalation_id}' not found.",
            )
        return escalation
