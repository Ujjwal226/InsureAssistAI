from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.tools.business_tools import create_claim_escalation, search_policy_documents
from app.core.config import settings
from app.models.user import User
from app.services.rag_service import NO_EVIDENCE_MESSAGE


def _register_and_login(client: TestClient, label: str) -> tuple[dict[str, str], str]:
    email = f"{label}_{uuid4().hex[:8]}@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": f"User {label}",
        },
    )
    assert reg.status_code == 201, reg.text
    user_id = reg.json()["id"]

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}, user_id


def test_rag_query_tenant_isolation_and_empty_policy_user(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(settings, "VECTOR_BACKEND", "pgvector")
    mock_groq = MagicMock()
    mock_groq.chat.completions.create.return_value = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content="The standard deductible is $500.")
            )
        ]
    )
    monkeypatch.setattr("app.services.rag_service.Groq", lambda **kwargs: mock_groq)

    headers_a, _ = _register_and_login(client, "rag_a")
    headers_b, _ = _register_and_login(client, "rag_b")

    # User A creates customer, policy, and uploads motor_policy_v1.pdf
    cust_a = client.post(
        "/api/v1/customers",
        json={"full_name": "RAG Owner A", "email": f"ra_{uuid4().hex[:8]}@example.com"},
        headers=headers_a,
    ).json()
    today = date.today()
    pol_a = client.post(
        "/api/v1/policies",
        json={
            "customer_id": cust_a["id"],
            "policy_number": f"POL-RAGA-{uuid4().hex[:8]}",
            "policy_type": "motor",
            "status": "active",
            "coverage_amount": "50000.00",
            "deductible": "500.00",
            "premium": "1200.00",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=365)).isoformat(),
        },
        headers=headers_a,
    ).json()
    pdf_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()
    up = client.post(
        "/api/v1/documents/upload",
        data={"policy_id": pol_a["id"], "version": "1"},
        files={"file": ("motor_policy_v1.pdf", pdf_bytes, "application/pdf")},
        headers=headers_a,
    )
    assert up.status_code == 201, up.text

    # User A can query with policy_id=None and gets citations from their policy
    q_a = client.post(
        "/api/v1/chat/policy-query",
        json={"question": "What is the standard deductible?"},
        headers=headers_a,
    )
    assert q_a.status_code == 200, q_a.text
    assert len(q_a.json()["citations"]) >= 1
    assert all(c["policy_id"] == pol_a["id"] for c in q_a.json()["citations"])

    # User B (zero policies) querying with policy_id=None gets NO_EVIDENCE_MESSAGE and []
    q_b_all = client.post(
        "/api/v1/chat/policy-query",
        json={"question": "What is the standard deductible?"},
        headers=headers_b,
    )
    assert q_b_all.status_code == 200
    assert q_b_all.json()["answer"] == NO_EVIDENCE_MESSAGE
    assert q_b_all.json()["citations"] == []

    # User B explicitly passing User A's policy_id gets 404
    q_b_explicit = client.post(
        "/api/v1/chat/policy-query",
        json={"question": "What is the standard deductible?", "policy_id": pol_a["id"]},
        headers=headers_b,
    )
    assert q_b_explicit.status_code == 404


def test_business_tools_and_investigation_reject_cross_tenant_ids(
    client: TestClient,
    db_session: Session,
):
    from uuid import UUID

    headers_a, user_a_id = _register_and_login(client, "tool_a")
    _, user_b_id = _register_and_login(client, "tool_b")

    cust_a = client.post(
        "/api/v1/customers",
        json={"full_name": "Tool A", "email": f"ta_{uuid4().hex[:8]}@example.com"},
        headers=headers_a,
    ).json()
    today = date.today()
    pol_a = client.post(
        "/api/v1/policies",
        json={
            "customer_id": cust_a["id"],
            "policy_number": f"POL-TA-{uuid4().hex[:8]}",
            "policy_type": "motor",
            "status": "active",
            "coverage_amount": "50000.00",
            "deductible": "500.00",
            "premium": "1200.00",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=365)).isoformat(),
        },
        headers=headers_a,
    ).json()
    clm_a = client.post(
        "/api/v1/claims",
        json={
            "claim_number": f"CLM-TA-{uuid4().hex[:8]}",
            "customer_id": cust_a["id"],
            "policy_id": pol_a["id"],
            "incident_date": today.isoformat(),
            "claimed_amount": "1500.00",
            "description": "Side mirror",
        },
        headers=headers_a,
    ).json()

    # Business tools reject User B's access to User A's policy and claim
    tool_pol = search_policy_documents(
        question="deductible",
        policy_id=pol_a["id"],
        db=db_session,
        user_id=UUID(user_b_id),
    )
    assert tool_pol["found"] is False

    tool_esc = create_claim_escalation(
        db=db_session,
        claim_id=clm_a["id"],
        reason="Missing docs",
        user_id=UUID(user_b_id),
    )
    assert tool_esc["created"] is False

    # LangGraph investigation endpoint rejects User B's access to User A's claim (404)
    headers_b, _ = _register_and_login(client, "inv_b")
    r_inv = client.post(
        f"/api/v1/claims/{clm_a['id']}/investigate",
        json={"question": "Investigate this claim."},
        headers=headers_b,
    )
    assert r_inv.status_code == 404


def test_builders_fail_closed_without_user_id(db_session: Session):
    from app.ai.graph.investigation_graph import build_investigation_graph
    from app.ai.tools.langchain_tools import build_business_tools

    with pytest.raises(ValueError, match="Authenticated user_id is required"):
        build_business_tools(db=db_session)

    with pytest.raises(ValueError, match="Authenticated user_id is required"):
        build_investigation_graph(db=db_session)
