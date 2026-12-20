from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.policy_chunk import PolicyChunk
from app.models.policy_chunk_v2 import PolicyChunkV2
from app.models.user import User


def test_e2e_pdf_ingestion_and_rag_with_pgvector(
    db_session: Session,
    client: TestClient,
    test_user: User,
    monkeypatch: pytest.MonkeyPatch,
):
    has_vector = db_session.execute(
        text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
    ).scalar()
    if has_vector != 1:
        pytest.skip("PostgreSQL 'vector' extension is not installed on TEST_DATABASE_URL.")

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

    # 1. Create dedicated test customer & motor policy
    cust_resp = client.post(
        "/api/v1/customers",
        json={
            "full_name": "E2E PgVector User",
            "email": f"e2e_pgv_{uuid4().hex[:8]}@example.com",
        },
    )
    assert cust_resp.status_code == 201, cust_resp.text
    customer_id = cust_resp.json()["id"]

    today = date.today()
    pol_resp = client.post(
        "/api/v1/policies",
        json={
            "customer_id": customer_id,
            "policy_number": f"POL-E2E-{uuid4().hex[:8]}",
            "policy_type": "motor",
            "status": "active",
            "coverage_amount": "50000.00",
            "deductible": "500.00",
            "premium": "1200.00",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=365)).isoformat(),
        },
    )
    assert pol_resp.status_code == 201, pol_resp.text
    policy_id = pol_resp.json()["id"]

    # 2. Upload motor_policy_v1.pdf (v1) and motor_policy_v2.pdf (v2)
    v1_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()
    up_v1 = client.post(
        "/api/v1/documents/upload",
        data={"policy_id": policy_id, "version": "1"},
        files={"file": ("motor_policy_v1.pdf", v1_bytes, "application/pdf")},
    )
    assert up_v1.status_code == 201, up_v1.text
    assert up_v1.json()["status"] == "completed"

    v2_bytes = Path("data/policies/motor_policy_v2.pdf").read_bytes()
    up_v2 = client.post(
        "/api/v1/documents/upload",
        data={"policy_id": policy_id, "version": "2"},
        files={"file": ("motor_policy_v2.pdf", v2_bytes, "application/pdf")},
    )
    assert up_v2.status_code == 201, up_v2.text

    # 3. Verify chunks & 384-dim embeddings persisted in active pgvector table
    chunk_model = (
        PolicyChunkV2
        if settings.ACTIVE_EMBEDDING_TABLE == "policy_chunks_v2"
        else PolicyChunk
    )
    chunks = db_session.scalars(
        select(chunk_model).where(chunk_model.policy_id == policy_id)
    ).all()
    assert len(chunks) >= 4
    assert all(len(c.embedding) == 384 for c in chunks)

    # 4. Query policy via POST /api/v1/chat/policy-query
    q_resp = client.post(
        "/api/v1/chat/policy-query",
        json={
            "question": "What is the standard deductible?",
            "policy_id": policy_id,
            "top_k": 3,
        },
    )
    assert q_resp.status_code == 200, q_resp.text
    q_data = q_resp.json()
    assert len(q_data["citations"]) >= 1
    assert q_data["citations"][0]["policy_id"] == policy_id

    # 5. Query version 2 specifically
    q_v2 = client.post(
        "/api/v1/chat/policy-query",
        json={
            "question": "windshield chip repair",
            "policy_id": policy_id,
            "version": 2,
            "top_k": 3,
        },
    )
    assert q_v2.status_code == 200, q_v2.text
    assert all(c["document_version"] == 2 for c in q_v2.json()["citations"])

    # 6. Policy isolation: unrelated policy_id is rejected with 404
    q_iso = client.post(
        "/api/v1/chat/policy-query",
        json={
            "question": "What is the standard deductible?",
            "policy_id": str(uuid4()),
            "top_k": 3,
        },
    )
    assert q_iso.status_code == 404
