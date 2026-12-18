from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.customer import Customer
from app.repositories.customer_repository import CustomerRepository
from app.schemas.customer import CustomerCreate


class CustomerService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = CustomerRepository(db)

    def create_customer(self, payload: CustomerCreate) -> Customer:
        existing = self.repo.get_by_email(payload.email)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Customer with email '{payload.email}' already exists.",
            )

        customer = Customer(**payload.model_dump())
        created = self.repo.create(customer)
        self.db.commit()
        self.db.refresh(created)
        return created

    def list_customers(self, skip: int = 0, limit: int = 100) -> list[Customer]:
        return self.repo.list_all(skip=skip, limit=limit)

    def get_customer(self, customer_id: UUID) -> Customer:
        customer = self.repo.get_by_id(customer_id)
        if customer is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Customer '{customer_id}' not found.",
            )
        return customer
