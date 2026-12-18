from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text

from app.core.config import settings
from app.core.database import SessionLocal
from app.main import app
from app.models.customer import Customer
from app.models.policy import Policy
from app.models.policy_chunk import PolicyChunk


def _pgvector_available() -> bool:
    try:
        eng = create_engine(settings.DATABASE_URL)
        with eng.connect() as conn:
            res = conn.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            ).scalar()
        eng.dispose()
        return res == 1
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _pgvector_available(),
    reason="PostgreSQL 'vector' extension is not installed on the current DATABASE_URL.",
)


def test_e2e_pdf_ingestion_and_rag_with_pgvector(monkeypatch):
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

    customer_id = None
    policy_id = None
    doc_v1_id = None
    doc_v2_id = None

    try:
        with TestClient(app, headers={"Authorization": f"Bearer {settings.API_KEY}"}) as client:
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
            doc_v1_id = up_v1.json()["id"]
            assert up_v1.json()["status"] == "completed"

            v2_bytes = Path("data/policies/motor_policy_v2.pdf").read_bytes()
            up_v2 = client.post(
                "/api/v1/documents/upload",
                data={"policy_id": policy_id, "version": "2"},
                files={"file": ("motor_policy_v2.pdf", v2_bytes, "application/pdf")},
            )
            assert up_v2.status_code == 201, up_v2.text
            doc_v2_id = up_v2.json()["id"]

            # 3. Verify chunks & 384-dim embeddings persisted in Neon policy_chunks
            db = SessionLocal()
            try:
                chunks = db.scalars(
                    select(PolicyChunk).where(PolicyChunk.policy_id == policy_id)
                ).all()
                assert len(chunks) >= 4
                assert all(len(c.embedding) == 384 for c in chunks)
            finally:
                db.close()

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

        # 5. Simulate FastAPI restart with a brand-new TestClient & repeat query
        with TestClient(app, headers={"Authorization": f"Bearer {settings.API_KEY}"}) as restarted_client:
            q_v2 = restarted_client.post(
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

            # Policy isolation: unrelated policy_id returns no evidence
            q_iso = restarted_client.post(
                "/api/v1/chat/policy-query",
                json={
                    "question": "What is the standard deductible?",
                    "policy_id": str(uuid4()),
                    "top_k": 3,
                },
            )
            assert q_iso.status_code == 200
            assert q_iso.json()["citations"] == []

    finally:
        # 6. Clean up dedicated test records only
        with TestClient(app, headers={"Authorization": f"Bearer {settings.API_KEY}"}) as cleanup_client:
            if doc_v1_id:
                cleanup_client.delete(f"/api/v1/documents/{doc_v1_id}")
            if doc_v2_id:
                cleanup_client.delete(f"/api/v1/documents/{doc_v2_id}")
        db = SessionLocal()
        try:
            if policy_id:
                pol = db.get(Policy, policy_id)
                if pol:
                    db.delete(pol)
            if customer_id:
                cust = db.get(Customer, customer_id)
                if cust:
                    db.delete(cust)
            db.commit()
        finally:
            db.close()
