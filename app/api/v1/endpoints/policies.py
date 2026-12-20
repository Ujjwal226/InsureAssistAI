from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.policy import PolicyCreate, PolicyResponse
from app.services.policy_service import PolicyService

router = APIRouter(prefix="/policies", tags=["Policies"])


@router.post("", response_model=PolicyResponse, status_code=status.HTTP_201_CREATED)
def create_policy(
    payload: PolicyCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return PolicyService(db).create_policy(payload, user_id=current_user.id)


@router.get("", response_model=list[PolicyResponse])
def list_policies(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    customer_id: Optional[UUID] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return PolicyService(db).list_policies(
        skip=skip, limit=limit, customer_id=customer_id, user_id=current_user.id
    )


@router.get("/{id}", response_model=PolicyResponse)
def get_policy(
    id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return PolicyService(db).get_policy(id, user_id=current_user.id)
