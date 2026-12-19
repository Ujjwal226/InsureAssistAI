import json
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.ai.graph.investigation_graph import build_investigation_graph
from app.ai.llm.groq_provider import LLMProviderError
from app.core.database import engine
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


def _seed_clm_2026_0001_like(db: Session):
    customer = CustomerService(db).create_customer(
        CustomerCreate(full_name="Aarav Sharma", email=f"aarav_{uuid4().hex[:8]}@example.com")
    )
    today = date.today()
    policy = PolicyService(db).create_policy(
        PolicyCreate(
            customer_id=customer.id,
            policy_number=f"POL-MTR-{uuid4().hex[:8]}",
            policy_type="motor",
            status="active",
            coverage_amount=Decimal("50000.00"),
            deductible=Decimal("500.00"),
            premium=Decimal("1200.00"),
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=335),
        )
    )
    claim = ClaimService(db).create_claim(
        ClaimCreate(
            claim_number=f"CLM-2026-{uuid4().hex[:6]}",
            policy_id=policy.id,
            customer_id=customer.id,
            incident_date=today,
            description="Rear-end collision at intersection",
            claimed_amount=Decimal("4500.00"),
        )
    )
    doc_svc = DocumentService(db)
    for doc_type in ["police_report", "repair_estimate"]:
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


def _mock_retriever(policy_id: str):
    retriever = MagicMock()
    retriever.retrieve.return_value = [
        {
            "chunk_id": "doc1_p3_c0",
            "text": "Required Documents: police_report, repair_estimate, driver_license, damage_photo.",
            "rrf_score": 0.033,
            "metadata": {
                "source_document": "motor_policy_v1.pdf",
                "page_number": 3,
                "section": "Section 3: Claim Procedures",
                "version": 1,
                "policy_id": policy_id,
            },
        }
    ]
    return retriever


def test_clm_2026_0001_contradiction_detected_and_sanitized(db_session: Session):
    _, policy, claim = _seed_clm_2026_0001_like(db_session)
    retriever = _mock_retriever(str(policy.id))

    # Simulate LLM contradicting verified submitted_documents
    contradictory_llm = MagicMock()
    contradictory_llm.chat_completion.return_value = json.dumps(
        {
            "relevant_policy_clauses": ["Section 3.2 Required Documents"],
            "coverage_considerations": ["Collision coverage applies up to $50,000."],
            "applicable_exclusions": [],
            "inconsistencies": ["police_report is missing from the claim file."],
            "potential_concerns": ["repair_estimate was not submitted by the claimant."],
            "recommended_next_actions": ["Request driver_license and damage_photo."],
            "requires_human_review": True,
            "uncertainty_notes": [],
        }
    )

    graph = build_investigation_graph(db=db_session, retriever=retriever, llm_provider=contradictory_llm)
    res = graph.invoke({"claim_id": str(claim.id), "question": "Investigate missing documents."})
    report = res["report"]

    # 1. Verified document lists are preserved
    assert report["required_documents"] == ["police_report", "repair_estimate", "driver_license", "damage_photo"]
    assert report["submitted_documents"] == ["police_report", "repair_estimate"]
    assert report["missing_documents"] == ["driver_license", "damage_photo"]
    assert report["document_completion_percentage"] == 50.0

    # 2. Contradictory LLM statements were removed and warnings recorded
    assert report["ai_analysis"]["inconsistencies"] == []
    assert report["potential_concerns"] == []
    assert any("Removed contradictory LLM statement" in w for w in report["limitations"])

    # 3. Escalation is driven by deterministic missing_documents, idempotent, and claim status unchanged
    assert report["escalation_created"] is True
    assert report["claim_status"] == "submitted"

    # Re-run to verify escalation idempotency
    res2 = graph.invoke({"claim_id": str(claim.id), "question": "Investigate missing documents."})
    assert res2["report"]["escalation_id"] == report["escalation_id"]


def test_valid_llm_response_preserved_and_failure_safe(db_session: Session):
    _, policy, claim = _seed_clm_2026_0001_like(db_session)
    retriever = _mock_retriever(str(policy.id))

    # Valid LLM response
    valid_llm = MagicMock()
    valid_llm.chat_completion.return_value = json.dumps(
        {
            "relevant_policy_clauses": ["Section 3.2 Required Documents"],
            "coverage_considerations": ["Collision coverage applies up to $50,000."],
            "applicable_exclusions": [],
            "inconsistencies": [],
            "potential_concerns": ["driver_license and damage_photo are still missing."],
            "recommended_next_actions": ["Request driver_license and damage_photo."],
            "requires_human_review": True,
            "uncertainty_notes": [],
        }
    )
    graph = build_investigation_graph(db=db_session, retriever=retriever, llm_provider=valid_llm)
    res = graph.invoke({"claim_id": str(claim.id), "question": "Investigate."})
    assert res["report"]["potential_concerns"] == ["driver_license and damage_photo are still missing."]
    assert res["report"]["limitations"] == [
        "This investigation is advisory only and does not modify the claim's status."
    ]

    # LLM failure still triggers safe human-review
    failing_llm = MagicMock()
    failing_llm.chat_completion.side_effect = LLMProviderError("Timeout", status_code=504)
    graph_fail = build_investigation_graph(db=db_session, retriever=retriever, llm_provider=failing_llm)
    res_fail = graph_fail.invoke({"claim_id": str(claim.id), "question": "Investigate."})
    assert res_fail["report"]["investigation_status"] == "needs_human_review"
    assert res_fail["report"]["human_review_required"] is True
    assert res_fail["report"]["claim_status"] == "submitted"
