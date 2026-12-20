from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.claim import Claim
from app.models.customer import Customer
from app.models.escalation import Escalation
from app.models.policy import Policy


class EscalationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, escalation: Escalation) -> Escalation:
        self.db.add(escalation)
        self.db.flush()
        self.db.refresh(escalation)
        return escalation

    def get_by_id(
        self, escalation_id: UUID, user_id: Optional[UUID] = None
    ) -> Optional[Escalation]:
        stmt = select(Escalation).where(Escalation.id == escalation_id)
        if user_id is not None:
            stmt = (
                stmt.join(Claim, Escalation.claim_id == Claim.id)
                .join(Policy, Claim.policy_id == Policy.id)
                .join(Customer, Policy.customer_id == Customer.id)
                .where(Customer.user_id == user_id)
            )
        return self.db.scalar(stmt)

    def get_unresolved_by_claim_and_reason(
        self,
        claim_id: UUID,
        reason: str,
    ) -> Optional[Escalation]:
        stmt = select(Escalation).where(
            Escalation.claim_id == claim_id,
            Escalation.reason == reason,
            Escalation.status.in_(["open", "in_progress"]),
        )
        return self.db.scalar(stmt)

    def list_all(
        self,
        skip: int = 0,
        limit: int = 100,
        claim_id: Optional[UUID] = None,
        status: Optional[str] = None,
        user_id: Optional[UUID] = None,
    ) -> list[Escalation]:
        stmt = select(Escalation)
        if user_id is not None:
            stmt = (
                stmt.join(Claim, Escalation.claim_id == Claim.id)
                .join(Policy, Claim.policy_id == Policy.id)
                .join(Customer, Policy.customer_id == Customer.id)
                .where(Customer.user_id == user_id)
            )
        if claim_id is not None:
            stmt = stmt.where(Escalation.claim_id == claim_id)
        if status is not None:
            stmt = stmt.where(Escalation.status == status)
        stmt = stmt.order_by(Escalation.created_at.desc()).offset(skip).limit(limit)
        return list(self.db.scalars(stmt).all())
