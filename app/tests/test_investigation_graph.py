import json
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.graph.investigation_graph import build_investigation_graph
from app.ai.llm.groq_provider import LLMProviderError
from app.core.config import settings
from app.core.database import engine, get_db
from app.main import app
from app.models.claim import Claim
from app.schemas.claim import ClaimCreate
from app.schemas.claim_document import ClaimDocumentCreate
from app.schemas.customer import CustomerCreate
from app.schemas.policy import PolicyCreate
from app.services.claim_service import ClaimService
from app.services.customer_service import CustomerService
from app.services.document_service import DocumentService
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


@pytest.fixture()
def client(db_session: Session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, headers={"Authorization": f"Bearer {settings.API_KEY}"}) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _seed_claim_with_docs(db: Session, complete_docs: bool = True):
    customer = CustomerService(db).create_customer(
        CustomerCreate(
            full_name="Graph Test User",
            email=f"graph_{uuid4().hex[:8]}@example.com",
        )
    )
    today = date.today()
    policy = PolicyService(db).create_policy(
        PolicyCreate(
            customer_id=customer.id,
            policy_number=f"POL-G-{uuid4().hex[:8]}",
            policy_type="motor",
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
            claim_number=f"CLM-G-{uuid4().hex[:8]}",
            policy_id=policy.id,
            customer_id=customer.id,
            incident_date=today,
            description="Rear bumper collision",
            claimed_amount=Decimal("2200.00"),
        )
    )
    if complete_docs:
        doc_svc = DocumentService(db)
        for doc_type in ["police_report", "repair_estimate", "driver_license", "damage_photo"]:
            doc_svc.submit_document(
                claim.id,
                ClaimDocumentCreate(
                    file_name=f"{doc_type}.pdf",
                    file_type="application/pdf",
                    file_path=f"/uploads/{doc_type}.pdf",
                    document_type=doc_type,
                ),
            )
    return customer, policy, claim


def _mock_retriever(policy_id: str, empty: bool = False):
    retriever = MagicMock()
    if empty:
        retriever.retrieve.return_value = []
    else:
        retriever.retrieve.return_value = [
            {
                "chunk_id": "doc1_p1_c0",
                "text": "Collision coverage applies up to $50,000 with a $500 deductible.",
                "rrf_score": 0.033,
                "metadata": {
                    "source_document": "motor_policy_v1.pdf",
                    "page_number": 1,
                    "section": "Section 1: Coverage Details",
                    "version": 1,
                    "policy_id": policy_id,
                },
            }
        ]
    return retriever


def _valid_llm_json(requires_human_review: bool = False) -> str:
    return json.dumps(
        {
            "relevant_policy_clauses": ["Section 1.1 Collision Coverage"],
            "coverage_considerations": ["Collision up to $50,000 with $500 deductible."],
            "applicable_exclusions": [],
            "inconsistencies": [],
            "potential_concerns": [],
            "recommended_next_actions": ["Proceed with standard adjuster review."],
            "requires_human_review": requires_human_review,
            "uncertainty_notes": [],
        }
    )


def test_graph_successful_routine_investigation(db_session: Session):
    _, policy, claim = _seed_claim_with_docs(db_session, complete_docs=True)
    retriever = _mock_retriever(str(policy.id))
    llm = MagicMock()
    llm.chat_completion.return_value = _valid_llm_json(requires_human_review=False)

    graph = build_investigation_graph(db=db_session, retriever=retriever, llm_provider=llm)
    res = graph.invoke({"claim_id": str(claim.id), "question": "Investigate coverage and docs."})
    report = res["report"]

    assert report["investigation_status"] == "completed"
    assert report["document_completion_percentage"] == 100.0
    assert report["escalation_created"] is False
    assert report["human_review_required"] is False
    assert len(report["citations"]) == 1
    assert report["citations"][0]["policy_id"] == str(policy.id)
    assert report["claim_status"] == "submitted"


def test_graph_invalid_and_nonexistent_claim(db_session: Session):
    retriever = _mock_retriever("unused")
    llm = MagicMock()
    graph = build_investigation_graph(db=db_session, retriever=retriever, llm_provider=llm)

    bad_id = graph.invoke({"claim_id": "not-a-uuid", "question": "Investigate"})
    assert bad_id["report"]["investigation_status"] == "failed"
    retriever.retrieve.assert_not_called()
    llm.chat_completion.assert_not_called()

    missing = graph.invoke({"claim_id": str(uuid4()), "question": "Investigate"})
    assert missing["report"]["investigation_status"] == "failed"
    retriever.retrieve.assert_not_called()
    llm.chat_completion.assert_not_called()


def test_graph_ownership_mismatch_stops_retrieval(db_session: Session):
    _, _, claim = _seed_claim_with_docs(db_session, complete_docs=True)
    other_cust = CustomerService(db_session).create_customer(
        CustomerCreate(full_name="Other", email=f"other_{uuid4().hex[:8]}@example.com")
    )
    claim_row = db_session.get(Claim, claim.id)
    claim_row.customer_id = other_cust.id
    db_session.flush()

    retriever = _mock_retriever("unused")
    llm = MagicMock()
    graph = build_investigation_graph(db=db_session, retriever=retriever, llm_provider=llm)
    res = graph.invoke({"claim_id": str(claim.id), "question": "Investigate"})

    assert res["report"]["investigation_status"] == "failed"
    retriever.retrieve.assert_not_called()
    llm.chat_completion.assert_not_called()


def test_graph_insufficient_evidence_triggers_escalation(db_session: Session):
    _, policy, claim = _seed_claim_with_docs(db_session, complete_docs=True)
    retriever = _mock_retriever(str(policy.id), empty=True)
    llm = MagicMock()

    graph = build_investigation_graph(db=db_session, retriever=retriever, llm_provider=llm)
    res = graph.invoke({"claim_id": str(claim.id), "question": "Is flood covered?"})
    report = res["report"]

    assert report["investigation_status"] == "insufficient_evidence"
    assert report["escalation_created"] is True
    assert report["human_review_required"] is True
    assert report["claim_status"] == "submitted"
    llm.chat_completion.assert_not_called()


def test_graph_llm_malformed_and_provider_failures(db_session: Session):
    _, policy, claim = _seed_claim_with_docs(db_session, complete_docs=True)
    retriever = _mock_retriever(str(policy.id))

    # Malformed JSON -> retries once, then needs_human_review + escalation
    llm_bad = MagicMock()
    llm_bad.chat_completion.return_value = "not valid json"
    graph_bad = build_investigation_graph(db=db_session, retriever=retriever, llm_provider=llm_bad)
    res_bad = graph_bad.invoke({"claim_id": str(claim.id), "question": "Investigate"})
    assert res_bad["report"]["investigation_status"] == "needs_human_review"
    assert res_bad["report"]["escalation_created"] is True
    assert llm_bad.chat_completion.call_count == 2

    # Rate limit -> needs_human_review + escalation (idempotent, reuses existing open escalation)
    llm_rate = MagicMock()
    llm_rate.chat_completion.side_effect = LLMProviderError("Rate limit exceeded", status_code=429)
    graph_rate = build_investigation_graph(db=db_session, retriever=retriever, llm_provider=llm_rate)
    res_rate = graph_rate.invoke({"claim_id": str(claim.id), "question": "Investigate"})
    assert res_rate["report"]["investigation_status"] == "needs_human_review"
    assert res_rate["report"]["escalation_created"] is True


def test_investigate_endpoint_api(client: TestClient, db_session: Session, monkeypatch):
    _, policy, claim = _seed_claim_with_docs(db_session, complete_docs=True)
    retriever = _mock_retriever(str(policy.id))
    llm = MagicMock()
    llm.chat_completion.return_value = _valid_llm_json(requires_human_review=False)

    monkeypatch.setattr(
        "app.api.v1.endpoints.claims.build_investigation_graph",
        lambda db: build_investigation_graph(db=db, retriever=retriever, llm_provider=llm),
    )

    resp = client.post(
        f"/api/v1/claims/{claim.id}/investigate",
        json={"question": "Investigate this claim."},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["investigation_status"] == "completed"
    assert data["claim_id"] == str(claim.id)

    # Nonexistent claim -> 404
    resp_404 = client.post(
        f"/api/v1/claims/{uuid4()}/investigate",
        json={"question": "Investigate this claim."},
    )
    assert resp_404.status_code == 404

    # Invalid request -> 422
    resp_422 = client.post(
        f"/api/v1/claims/{claim.id}/investigate",
        json={"question": "hi"},
    )
    assert resp_422.status_code == 422
