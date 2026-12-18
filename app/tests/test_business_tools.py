import io
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import httpx
import pytest
from fastapi import UploadFile
from groq import APIError, RateLimitError
from sqlalchemy.orm import Session

from app.ai.llm.groq_provider import GroqProvider, LLMProviderError
from app.ai.retrieval.hybrid_retriever import HybridRetriever
from app.ai.retrieval.vector_store import ChromaVectorStore
from app.ai.tools.business_tools import (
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
from app.core.database import engine
from app.schemas.claim import ClaimCreate
from app.schemas.claim_document import ClaimDocumentCreate
from app.schemas.customer import CustomerCreate
from app.schemas.policy import PolicyCreate
from app.services.claim_service import ClaimService
from app.services.customer_service import CustomerService
from app.services.document_service import DocumentService
from app.services.policy_document_service import PolicyDocumentService
from app.services.policy_service import PolicyService


@pytest.fixture()
def db_session():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def _seed_claim_graph(db: Session, policy_type: str = "motor"):
    customer = CustomerService(db).create_customer(
        CustomerCreate(
            full_name="Tool Test User",
            email=f"tool_{uuid4().hex[:8]}@example.com",
            phone="+1-555-0000",
        )
    )
    today = date.today()
    policy = PolicyService(db).create_policy(
        PolicyCreate(
            customer_id=customer.id,
            policy_number=f"POL-TOOL-{uuid4().hex[:8]}",
            policy_type=policy_type,
            status="active",
            coverage_amount=Decimal("50000.00"),
            deductible=Decimal("500.00"),
            premium=Decimal("1200.00"),
            start_date=today - timedelta(days=10),
            end_date=today + timedelta(days=355),
        )
    )
    claim = ClaimService(db).create_claim(
        ClaimCreate(
            claim_number=f"CLM-TOOL-{uuid4().hex[:8]}",
            policy_id=policy.id,
            customer_id=customer.id,
            incident_date=today,
            description="Test claim for business tools",
            claimed_amount=Decimal("2500.00"),
        )
    )
    return customer, policy, claim


def test_customer_policy_claim_tools_and_missing_records(db_session: Session):
    customer, policy, claim = _seed_claim_graph(db_session)

    # Valid lookups
    c_res = get_customer_details(db_session, customer.id)
    assert c_res["found"] is True
    assert c_res["full_name"] == customer.full_name
    assert "email" not in c_res  # Minimized exposure
    assert "phone" not in c_res  # Minimized exposure

    p_res = get_policy_details(db_session, policy.id)
    assert p_res["found"] is True
    assert p_res["policy_number"] == policy.policy_number

    cl_res = get_claim_details(db_session, claim.id)
    assert cl_res["found"] is True
    assert cl_res["claim_number"] == claim.claim_number

    st_res = get_claim_status(db_session, claim.id)
    assert st_res["found"] is True
    assert st_res["status"] == "submitted"

    # Nonexistent IDs
    missing_id = uuid4()
    assert get_customer_details(db_session, missing_id)["found"] is False
    assert get_policy_details(db_session, missing_id)["found"] is False
    assert get_claim_details(db_session, missing_id)["found"] is False
    assert get_claim_status(db_session, missing_id)["found"] is False

    # Invalid UUIDs
    assert get_customer_details(db_session, "not-a-uuid")["error"] == "validation_error"
    assert get_policy_details(db_session, "bad-uuid")["error"] == "validation_error"
    assert get_claim_details(db_session, "123")["error"] == "validation_error"


def test_missing_and_complete_documents_tools(db_session: Session):
    _, _, claim = _seed_claim_graph(db_session, policy_type="motor")

    req_res = get_required_documents(db_session, claim.id)
    assert req_res["found"] is True
    assert req_res["required_documents"] == [
        "police_report",
        "repair_estimate",
        "driver_license",
        "damage_photo",
    ]

    # Submit 2 of 4 required documents -> 50%
    doc_service = DocumentService(db_session)
    for doc_type in ["police_report", "repair_estimate"]:
        doc_service.submit_document(
            claim.id,
            ClaimDocumentCreate(
                file_name=f"{doc_type}.pdf",
                file_type="application/pdf",
                file_path=f"/uploads/{doc_type}.pdf",
                document_type=doc_type,
            ),
        )

    sub_res = get_submitted_documents(db_session, claim.id)
    assert len(sub_res["submitted_documents"]) == 2

    miss_res = get_missing_documents(db_session, claim.id)
    assert miss_res["completion_percentage"] == 50.0
    assert miss_res["document_status"] == "incomplete"
    assert set(miss_res["missing_documents"]) == {"driver_license", "damage_photo"}

    # Submit remaining 2 -> 100%
    for doc_type in ["driver_license", "damage_photo"]:
        doc_service.submit_document(
            claim.id,
            ClaimDocumentCreate(
                file_name=f"{doc_type}.pdf",
                file_type="application/pdf",
                file_path=f"/uploads/{doc_type}.pdf",
                document_type=doc_type,
            ),
        )

    complete_res = get_missing_documents(db_session, claim.id)
    assert complete_res["completion_percentage"] == 100.0
    assert complete_res["document_status"] == "complete"
    assert complete_res["missing_documents"] == []


@pytest.mark.asyncio
async def test_search_policy_documents_tool(db_session: Session, tmp_path: Path):
    _, policy, _ = _seed_claim_graph(db_session, policy_type="motor")
    vector_store = ChromaVectorStore(persist_directory=str(tmp_path / "chroma"))
    pdf_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()

    await PolicyDocumentService(db=db_session, vector_store=vector_store).ingest_pdf(
        policy_id=policy.id,
        file=UploadFile(filename="motor_policy_v1.pdf", file=io.BytesIO(pdf_bytes)),
        version=1,
    )

    retriever = HybridRetriever(vector_store=vector_store)
    res = search_policy_documents(
        question="What is the standard deductible?",
        policy_id=policy.id,
        retriever=retriever,
    )
    assert res["found"] is True
    assert res["sufficient_evidence"] is True
    assert len(res["results"]) >= 1
    assert res["results"][0]["policy_id"] == str(policy.id)

    # Insufficient evidence for unrelated policy
    no_res = search_policy_documents(
        question="What is the standard deductible?",
        policy_id=uuid4(),
        retriever=retriever,
    )
    assert no_res["found"] is False
    assert no_res["sufficient_evidence"] is False


def test_create_claim_escalation_tool(db_session: Session):
    _, _, claim = _seed_claim_graph(db_session)

    esc_res = create_claim_escalation(
        db=db_session,
        claim_id=claim.id,
        reason="High-value claim requires senior adjuster review",
        description="Claimed amount exceeds automated threshold.",
        priority="high",
    )
    assert esc_res["created"] is True
    assert esc_res["claim_id"] == str(claim.id)
    assert esc_res["status"] == "open"

    # Claim status must remain unchanged
    assert get_claim_status(db_session, claim.id)["status"] == "submitted"


def test_groq_provider_rate_limit_and_api_error():
    dummy_req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    dummy_resp = httpx.Response(429, request=dummy_req)

    mock_client = MagicMock()
    mock_client.chat.completions.create.side_effect = RateLimitError(
        "Rate limit exceeded",
        response=dummy_resp,
        body=None,
    )
    provider = GroqProvider(client=mock_client)
    with pytest.raises(LLMProviderError) as exc_info:
        provider.chat_completion([{"role": "user", "content": "Hello"}])
    assert exc_info.value.status_code == 429

    mock_client.chat.completions.create.side_effect = APIError(
        "Internal error",
        request=dummy_req,
        body=None,
    )
    with pytest.raises(LLMProviderError) as exc_info2:
        provider.chat_completion([{"role": "user", "content": "Hello"}])
    assert exc_info2.value.status_code == 503
