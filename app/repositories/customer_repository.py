from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.customer import Customer


class CustomerRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, customer: Customer) -> Customer:
        self.db.add(customer)
        self.db.flush()
        self.db.refresh(customer)
        return customer

    def get_by_id(
        self, customer_id: UUID, user_id: Optional[UUID] = None
    ) -> Optional[Customer]:
        stmt = select(Customer).where(Customer.id == customer_id)
        if user_id is not None:
            stmt = stmt.where(Customer.user_id == user_id)
        return self.db.scalar(stmt)

    def get_by_email(self, email: str) -> Optional[Customer]:
        stmt = select(Customer).where(Customer.email == email)
        return self.db.scalar(stmt)

    def list_all(
        self, skip: int = 0, limit: int = 100, user_id: Optional[UUID] = None
    ) -> list[Customer]:
        stmt = select(Customer)
        if user_id is not None:
            stmt = stmt.where(Customer.user_id == user_id)
        stmt = stmt.order_by(Customer.created_at.desc()).offset(skip).limit(limit)
        return list(self.db.scalars(stmt).all())
