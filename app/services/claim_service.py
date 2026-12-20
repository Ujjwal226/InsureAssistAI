from datetime import date
from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.claim import Claim
from app.repositories.claim_repository import ClaimRepository
from app.repositories.customer_repository import CustomerRepository
from app.repositories.policy_repository import PolicyRepository
from app.schemas.claim import ClaimCreate, ClaimStatusUpdate

ALLOWED_CLAIM_TRANSITIONS: dict[str, set[str]] = {
    "submitted": {"under_review", "escalated", "rejected"},
    "under_review": {"approved", "rejected", "escalated"},
    "escalated": {"under_review", "approved", "rejected"},
    "approved": {"settled"},
    "rejected": set(),
    "settled": set(),
}


class ClaimService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = ClaimRepository(db)
        self.policy_repo = PolicyRepository(db)
        self.customer_repo = CustomerRepository(db)

    def create_claim(
        self, payload: ClaimCreate, user_id: Optional[UUID] = None
    ) -> Claim:
        existing = self.repo.get_by_claim_number(payload.claim_number)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Claim with number '{payload.claim_number}' already exists.",
            )

        customer = self.customer_repo.get_by_id(payload.customer_id, user_id=user_id)
        if customer is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Customer '{payload.customer_id}' not found.",
            )

        policy = self.policy_repo.get_by_id(payload.policy_id, user_id=user_id)
        if policy is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Policy '{payload.policy_id}' not found.",
            )

        if policy.customer_id != payload.customer_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Claim customer_id does not match the policy owner.",
            )

        if policy.status in ("expired", "cancelled") or policy.end_date < date.today():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot create claim against {policy.status} or expired policy.",
            )

        claim = Claim(**payload.model_dump(), status="submitted")
        created = self.repo.create(claim)
        self.db.commit()
        self.db.refresh(created)
        return created

    def list_claims(
        self,
        skip: int = 0,
        limit: int = 100,
        customer_id: Optional[UUID] = None,
        policy_id: Optional[UUID] = None,
        status_filter: Optional[str] = None,
        user_id: Optional[UUID] = None,
    ) -> list[Claim]:
        return self.repo.list_all(
            skip=skip,
            limit=limit,
            customer_id=customer_id,
            policy_id=policy_id,
            status=status_filter,
            user_id=user_id,
        )

    def get_claim(self, claim_id: UUID, user_id: Optional[UUID] = None) -> Claim:
        claim = self.repo.get_by_id(claim_id, user_id=user_id)
        if claim is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Claim '{claim_id}' not found.",
            )
        return claim

    def update_claim_status(
        self,
        claim_id: UUID,
        payload: ClaimStatusUpdate,
        user_id: Optional[UUID] = None,
    ) -> Claim:
        claim = self.get_claim(claim_id, user_id=user_id)
        allowed = ALLOWED_CLAIM_TRANSITIONS.get(claim.status, set())
        if payload.status not in allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Invalid status transition from '{claim.status}' to '{payload.status}'."
                ),
            )

        claim.status = payload.status
        if payload.approved_amount is not None:
            claim.approved_amount = payload.approved_amount
        if payload.ai_summary is not None:
            claim.ai_summary = payload.ai_summary

        updated = self.repo.update(claim)
        self.db.commit()
        self.db.refresh(updated)
        return updated
