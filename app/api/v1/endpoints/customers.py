from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.customer import CustomerCreate, CustomerResponse
from app.services.customer_service import CustomerService

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.post("", response_model=CustomerResponse, status_code=status.HTTP_201_CREATED)
def create_customer(
    payload: CustomerCreate,
    db: Session = Depends(get_db),
):
    return CustomerService(db).create_customer(payload)


@router.get("", response_model=list[CustomerResponse])
def list_customers(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    return CustomerService(db).list_customers(skip=skip, limit=limit)


@router.get("/{id}", response_model=CustomerResponse)
def get_customer(
    id: UUID,
    db: Session = Depends(get_db),
):
    return CustomerService(db).get_customer(id)
