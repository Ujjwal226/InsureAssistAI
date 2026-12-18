from fastapi import APIRouter

from app.schemas.policy_document import PolicyQueryRequest, PolicyQueryResponse
from app.services.rag_service import RAGService

router = APIRouter(prefix="/chat", tags=["Policy RAG Chat"])


@router.post("/policy-query", response_model=PolicyQueryResponse)
def query_policy(payload: PolicyQueryRequest):
    return RAGService().answer_policy_question(payload)
