from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.policy import Policy


class PolicyRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, policy: Policy) -> Policy:
        self.db.add(policy)
        self.db.flush()
        self.db.refresh(policy)
        return policy

    def get_by_id(
        self, policy_id: UUID, user_id: Optional[UUID] = None
    ) -> Optional[Policy]:
        stmt = select(Policy).where(Policy.id == policy_id)
        if user_id is not None:
            stmt = stmt.join(Customer, Policy.customer_id == Customer.id).where(
                Customer.user_id == user_id
            )
        return self.db.scalar(stmt)

    def get_by_policy_number(self, policy_number: str) -> Optional[Policy]:
        stmt = select(Policy).where(Policy.policy_number == policy_number)
        return self.db.scalar(stmt)

    def list_all(
        self,
        skip: int = 0,
        limit: int = 100,
        customer_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
    ) -> list[Policy]:
        stmt = select(Policy)
        if user_id is not None:
            stmt = stmt.join(Customer, Policy.customer_id == Customer.id).where(
                Customer.user_id == user_id
            )
        if customer_id is not None:
            stmt = stmt.where(Policy.customer_id == customer_id)
        stmt = stmt.order_by(Policy.created_at.desc()).offset(skip).limit(limit)
        return list(self.db.scalars(stmt).all())
