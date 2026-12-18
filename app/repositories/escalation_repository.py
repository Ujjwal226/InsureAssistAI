from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.escalation import Escalation


class EscalationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, escalation: Escalation) -> Escalation:
        self.db.add(escalation)
        self.db.flush()
        self.db.refresh(escalation)
        return escalation

    def get_by_id(self, escalation_id: UUID) -> Optional[Escalation]:
        stmt = select(Escalation).where(Escalation.id == escalation_id)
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
    ) -> list[Escalation]:
        stmt = select(Escalation).order_by(Escalation.created_at.desc())
        if claim_id is not None:
            stmt = stmt.where(Escalation.claim_id == claim_id)
        if status is not None:
            stmt = stmt.where(Escalation.status == status)
        stmt = stmt.offset(skip).limit(limit)
        return list(self.db.scalars(stmt).all())
