from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.policy_document import PolicyQueryRequest, PolicyQueryResponse
from app.services.rag_service import RAGService

router = APIRouter(prefix="/chat", tags=["Policy RAG Chat"])


@router.post("/policy-query", response_model=PolicyQueryResponse)
def query_policy(
    payload: PolicyQueryRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return RAGService().answer_policy_question(
        payload, db=db, user_id=current_user.id
    )
