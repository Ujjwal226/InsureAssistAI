from typing import Optional
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.models.policy import Policy
from app.models.policy_document import PolicyDocument


class PolicyDocumentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, doc: PolicyDocument) -> PolicyDocument:
        self.db.add(doc)
        self.db.flush()
        self.db.refresh(doc)
        return doc

    def get_by_id(
        self, document_id: UUID, user_id: Optional[UUID] = None
    ) -> Optional[PolicyDocument]:
        stmt = select(PolicyDocument).where(PolicyDocument.id == document_id)
        if user_id is not None:
            stmt = (
                stmt.join(Policy, PolicyDocument.policy_id == Policy.id)
                .join(Customer, Policy.customer_id == Customer.id)
                .where(Customer.user_id == user_id)
            )
        return self.db.scalar(stmt)

    def get_by_policy_and_hash(
        self,
        policy_id: UUID,
        file_hash: str,
        version: Optional[int] = None,
    ) -> Optional[PolicyDocument]:
        stmt = select(PolicyDocument).where(
            PolicyDocument.policy_id == policy_id,
            PolicyDocument.file_hash == file_hash,
        )
        if version is not None:
            stmt = stmt.where(PolicyDocument.version == version)
        return self.db.scalar(stmt)

    def get_max_version(self, policy_id: UUID, file_name: str) -> int:
        stmt = select(func.max(PolicyDocument.version)).where(
            PolicyDocument.policy_id == policy_id,
            PolicyDocument.file_name == file_name,
        )
        result = self.db.scalar(stmt)
        return int(result) if result is not None else 0

    def list_all(
        self,
        skip: int = 0,
        limit: int = 100,
        policy_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
    ) -> list[PolicyDocument]:
        stmt = select(PolicyDocument)
        if user_id is not None:
            stmt = (
                stmt.join(Policy, PolicyDocument.policy_id == Policy.id)
                .join(Customer, Policy.customer_id == Customer.id)
                .where(Customer.user_id == user_id)
            )
        if policy_id is not None:
            stmt = stmt.where(PolicyDocument.policy_id == policy_id)
        stmt = stmt.order_by(PolicyDocument.created_at.desc()).offset(skip).limit(limit)
        return list(self.db.scalars(stmt).all())

    def update(self, doc: PolicyDocument) -> PolicyDocument:
        self.db.add(doc)
        self.db.flush()
        self.db.refresh(doc)
        return doc

    def delete(self, doc: PolicyDocument) -> None:
        self.db.delete(doc)
        self.db.flush()
