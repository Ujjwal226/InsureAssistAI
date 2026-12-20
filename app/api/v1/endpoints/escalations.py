from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.escalation import EscalationResponse
from app.services.escalation_service import EscalationService

router = APIRouter(prefix="/escalations", tags=["Escalations"])


@router.get("", response_model=list[EscalationResponse])
def list_escalations(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    claim_id: Optional[UUID] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return EscalationService(db).list_escalations(
        skip=skip,
        limit=limit,
        claim_id=claim_id,
        status_filter=status_filter,
        user_id=current_user.id,
    )


@router.get("/{id}", response_model=EscalationResponse)
def get_escalation(
    id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return EscalationService(db).get_escalation(id, user_id=current_user.id)
