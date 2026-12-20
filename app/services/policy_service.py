from typing import Optional
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.policy import Policy
from app.repositories.customer_repository import CustomerRepository
from app.repositories.policy_repository import PolicyRepository
from app.schemas.policy import PolicyCreate


class PolicyService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = PolicyRepository(db)
        self.customer_repo = CustomerRepository(db)

    def create_policy(
        self, payload: PolicyCreate, user_id: Optional[UUID] = None
    ) -> Policy:
        customer = self.customer_repo.get_by_id(payload.customer_id, user_id=user_id)
        if customer is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Customer '{payload.customer_id}' not found.",
            )

        existing = self.repo.get_by_policy_number(payload.policy_number)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Policy with number '{payload.policy_number}' already exists.",
            )

        policy = Policy(**payload.model_dump())
        created = self.repo.create(policy)
        self.db.commit()
        self.db.refresh(created)
        return created

    def list_policies(
        self,
        skip: int = 0,
        limit: int = 100,
        customer_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
    ) -> list[Policy]:
        return self.repo.list_all(
            skip=skip, limit=limit, customer_id=customer_id, user_id=user_id
        )

    def get_policy(self, policy_id: UUID, user_id: Optional[UUID] = None) -> Policy:
        policy = self.repo.get_by_id(policy_id, user_id=user_id)
        if policy is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Policy '{policy_id}' not found.",
            )
        return policy
