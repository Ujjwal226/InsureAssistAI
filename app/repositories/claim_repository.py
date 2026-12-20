from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.claim import Claim
from app.models.customer import Customer
from app.models.policy import Policy


class ClaimRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, claim: Claim) -> Claim:
        self.db.add(claim)
        self.db.flush()
        self.db.refresh(claim)
        return claim

    def get_by_id(
        self, claim_id: UUID, user_id: Optional[UUID] = None
    ) -> Optional[Claim]:
        stmt = select(Claim).where(Claim.id == claim_id)
        if user_id is not None:
            stmt = (
                stmt.join(Policy, Claim.policy_id == Policy.id)
                .join(Customer, Policy.customer_id == Customer.id)
                .where(Customer.user_id == user_id)
            )
        return self.db.scalar(stmt)

    def get_by_claim_number(self, claim_number: str) -> Optional[Claim]:
        stmt = select(Claim).where(Claim.claim_number == claim_number)
        return self.db.scalar(stmt)

    def list_all(
        self,
        skip: int = 0,
        limit: int = 100,
        customer_id: Optional[UUID] = None,
        policy_id: Optional[UUID] = None,
        status: Optional[str] = None,
        user_id: Optional[UUID] = None,
    ) -> list[Claim]:
        stmt = select(Claim)
        if user_id is not None:
            stmt = (
                stmt.join(Policy, Claim.policy_id == Policy.id)
                .join(Customer, Policy.customer_id == Customer.id)
                .where(Customer.user_id == user_id)
            )
        if customer_id is not None:
            stmt = stmt.where(Claim.customer_id == customer_id)
        if policy_id is not None:
            stmt = stmt.where(Claim.policy_id == policy_id)
        if status is not None:
            stmt = stmt.where(Claim.status == status)
        stmt = stmt.order_by(Claim.created_at.desc()).offset(skip).limit(limit)
        return list(self.db.scalars(stmt).all())

    def update(self, claim: Claim) -> Claim:
        self.db.add(claim)
        self.db.flush()
        self.db.refresh(claim)
        return claim
