from contextlib import contextmanager
from typing import Any, Callable, Iterator, Optional
from uuid import UUID

from langchain_core.tools import StructuredTool
from sqlalchemy.orm import Session

from app.ai.retrieval.hybrid_retriever import HybridRetriever
from app.ai.tools.business_tools import (
    ClaimIdInput,
    CreateEscalationInput,
    CustomerIdInput,
    PolicyIdInput,
    SearchPolicyDocumentsInput,
    create_claim_escalation,
    get_claim_details,
    get_claim_status,
    get_customer_details,
    get_missing_documents,
    get_policy_details,
    get_required_documents,
    get_submitted_documents,
    search_policy_documents,
)
from app.core.database import SessionLocal


def build_business_tools(
    db: Optional[Session] = None,
    retriever: Optional[HybridRetriever] = None,
    session_factory: Optional[Callable[[], Session]] = None,
    user_id: Optional[UUID] = None,
) -> list[StructuredTool]:
    """
    Build all nine LangChain-compatible StructuredTool instances.

    Infrastructure dependencies (db, retriever, session_factory, user_id) are
    bound via closures and never exposed in the model-visible tool schemas.
    """
    if user_id is None:
        raise ValueError("Authenticated user_id is required to build business tools.")
    factory = session_factory or SessionLocal

    @contextmanager
    def _get_session() -> Iterator[Session]:
        if db is not None:
            yield db
            return
        session = factory()
        try:
            yield session
        finally:
            session.close()

    def _safe_db_call(fn: Callable[..., dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        try:
            with _get_session() as session:
                return fn(session, **kwargs)
        except Exception:
            return {
                "found": False,
                "error": "internal_error",
                "detail": "An internal error occurred while executing the tool.",
            }

    def _get_customer_details(customer_id: UUID) -> dict[str, Any]:
        return _safe_db_call(get_customer_details, customer_id=customer_id)

    def _get_policy_details(policy_id: UUID) -> dict[str, Any]:
        return _safe_db_call(get_policy_details, policy_id=policy_id)

    def _get_claim_details(claim_id: UUID) -> dict[str, Any]:
        return _safe_db_call(get_claim_details, claim_id=claim_id)

    def _get_claim_status(claim_id: UUID) -> dict[str, Any]:
        return _safe_db_call(get_claim_status, claim_id=claim_id)

    def _get_required_documents(claim_id: UUID) -> dict[str, Any]:
        return _safe_db_call(get_required_documents, claim_id=claim_id)

    def _get_submitted_documents(claim_id: UUID) -> dict[str, Any]:
        return _safe_db_call(get_submitted_documents, claim_id=claim_id)

    def _get_missing_documents(claim_id: UUID) -> dict[str, Any]:
        return _safe_db_call(get_missing_documents, claim_id=claim_id)

    def _search_policy_documents(
        question: str,
        policy_id: UUID,
        version: Optional[int] = None,
        top_k: int = 5,
    ) -> dict[str, Any]:
        try:
            return search_policy_documents(
                question=question,
                policy_id=policy_id,
                version=version,
                top_k=top_k,
                retriever=retriever,
            )
        except Exception:
            return {
                "found": False,
                "error": "internal_error",
                "detail": "An internal error occurred while searching policy documents.",
            }

    def _create_claim_escalation(
        claim_id: UUID,
        reason: str,
        description: Optional[str] = None,
        priority: str = "medium",
    ) -> dict[str, Any]:
        return _safe_db_call(
            create_claim_escalation,
            claim_id=claim_id,
            reason=reason,
            description=description,
            priority=priority,
        )

    return [
        StructuredTool.from_function(
            func=_get_customer_details,
            name="get_customer_details",
            description=(
                "Retrieve minimal, non-sensitive customer details (ID, full name, email) "
                "for a given customer UUID. Use this when you need to identify the policyholder."
            ),
            args_schema=CustomerIdInput,
        ),
        StructuredTool.from_function(
            func=_get_policy_details,
            name="get_policy_details",
            description=(
                "Retrieve insurance policy details including policy number, type, status, "
                "coverage amount, deductible, premium, and effective dates by policy UUID."
            ),
            args_schema=PolicyIdInput,
        ),
        StructuredTool.from_function(
            func=_get_claim_details,
            name="get_claim_details",
            description=(
                "Retrieve full details of an insurance claim including claim number, policy ID, "
                "customer ID, status, incident date, description, and claimed amount by claim UUID."
            ),
            args_schema=ClaimIdInput,
        ),
        StructuredTool.from_function(
            func=_get_claim_status,
            name="get_claim_status",
            description=(
                "Retrieve the current processing status and claim number of an insurance claim "
                "by claim UUID."
            ),
            args_schema=ClaimIdInput,
        ),
        StructuredTool.from_function(
            func=_get_required_documents,
            name="get_required_documents",
            description=(
                "Retrieve the deterministically required document types for an insurance claim "
                "based on its associated policy type."
            ),
            args_schema=ClaimIdInput,
        ),
        StructuredTool.from_function(
            func=_get_submitted_documents,
            name="get_submitted_documents",
            description=(
                "Retrieve all documents already submitted for an insurance claim by claim UUID."
            ),
            args_schema=ClaimIdInput,
        ),
        StructuredTool.from_function(
            func=_get_missing_documents,
            name="get_missing_documents",
            description=(
                "Retrieve the required, submitted, and missing documents for an insurance claim, "
                "along with completion percentage. Results are calculated deterministically by the application."
            ),
            args_schema=ClaimIdInput,
        ),
        StructuredTool.from_function(
            func=_search_policy_documents,
            name="search_policy_documents",
            description=(
                "Search policy documents for relevant coverage clauses, exclusions, deductibles, "
                "and claim conditions. Always provide the applicable policy ID."
            ),
            args_schema=SearchPolicyDocumentsInput,
        ),
        StructuredTool.from_function(
            func=_create_claim_escalation,
            name="create_claim_escalation",
            description=(
                "Create a claim escalation record for human adjuster review when a claim requires "
                "escalation. Does not modify claim status or make coverage decisions."
            ),
            args_schema=CreateEscalationInput,
        ),
    ]
