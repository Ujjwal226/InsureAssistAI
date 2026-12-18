from datetime import date, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import engine, get_db
from app.main import app
from sqlalchemy.orm import Session


@pytest.fixture()
def client():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)

    def override_get_db():
        try:
            yield session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, headers={"Authorization": f"Bearer {settings.API_KEY}"}) as test_client:
        yield test_client

    app.dependency_overrides.clear()
    session.close()
    transaction.rollback()
    connection.close()


def _create_customer(client: TestClient, email: str | None = None) -> dict:
    unique = uuid4().hex[:8]
    payload = {
        "full_name": f"Test User {unique}",
        "email": email or f"user_{unique}@example.com",
        "phone": "+1-555-9999",
    }
    resp = client.post("/api/v1/customers", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _create_policy(
    client: TestClient,
    customer_id: str,
    policy_type: str = "motor",
    status: str = "active",
    end_date: date | None = None,
    policy_number: str | None = None,
) -> dict:
    today = date.today()
    start = today - timedelta(days=30)
    end = end_date or (today + timedelta(days=335))
    if end < start:
        start = end - timedelta(days=365)
    payload = {
        "customer_id": customer_id,
        "policy_number": policy_number or f"POL-TEST-{uuid4().hex[:8]}",
        "policy_type": policy_type,
        "status": status,
        "coverage_amount": "50000.00",
        "deductible": "500.00",
        "premium": "1200.00",
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
    }
    resp = client.post("/api/v1/policies", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_customer_creation_and_retrieval(client: TestClient):
    created = _create_customer(client)
    cid = created["id"]

    get_resp = client.get(f"/api/v1/customers/{cid}")
    assert get_resp.status_code == 200
    assert get_resp.json()["email"] == created["email"]

    list_resp = client.get("/api/v1/customers")
    assert list_resp.status_code == 200
    assert any(c["id"] == cid for c in list_resp.json())


def test_duplicate_customer_email(client: TestClient):
    email = f"dup_{uuid4().hex[:8]}@example.com"
    _create_customer(client, email=email)

    resp = client.post(
        "/api/v1/customers",
        json={"full_name": "Duplicate", "email": email},
    )
    assert resp.status_code == 409


def test_policy_creation_and_retrieval(client: TestClient):
    customer = _create_customer(client)
    policy = _create_policy(client, customer["id"])
    pid = policy["id"]

    get_resp = client.get(f"/api/v1/policies/{pid}")
    assert get_resp.status_code == 200
    assert get_resp.json()["policy_number"] == policy["policy_number"]

    list_resp = client.get("/api/v1/policies")
    assert list_resp.status_code == 200
    assert any(p["id"] == pid for p in list_resp.json())


def test_duplicate_policy_number(client: TestClient):
    customer = _create_customer(client)
    p_num = f"POL-DUP-{uuid4().hex[:6]}"
    _create_policy(client, customer["id"], policy_number=p_num)

    today = date.today()
    resp = client.post(
        "/api/v1/policies",
        json={
            "customer_id": customer["id"],
            "policy_number": p_num,
            "policy_type": "health",
            "status": "active",
            "coverage_amount": "10000.00",
            "deductible": "100.00",
            "premium": "500.00",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=365)).isoformat(),
        },
    )
    assert resp.status_code == 409


def test_claim_creation_and_retrieval(client: TestClient):
    customer = _create_customer(client)
    policy = _create_policy(client, customer["id"])

    claim_payload = {
        "claim_number": f"CLM-TEST-{uuid4().hex[:8]}",
        "policy_id": policy["id"],
        "customer_id": customer["id"],
        "incident_date": date.today().isoformat(),
        "description": "Minor bumper damage",
        "claimed_amount": "1500.00",
    }
    resp = client.post("/api/v1/claims", json=claim_payload)
    assert resp.status_code == 201, resp.text
    claim = resp.json()
    assert claim["status"] == "submitted"

    get_resp = client.get(f"/api/v1/claims/{claim['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["claim_number"] == claim_payload["claim_number"]


def test_invalid_customer_policy_relationship(client: TestClient):
    owner = _create_customer(client)
    other_customer = _create_customer(client)
    policy = _create_policy(client, owner["id"])

    resp = client.post(
        "/api/v1/claims",
        json={
            "claim_number": f"CLM-MISMATCH-{uuid4().hex[:6]}",
            "policy_id": policy["id"],
            "customer_id": other_customer["id"],
            "incident_date": date.today().isoformat(),
            "description": "Mismatched owner",
            "claimed_amount": "1000.00",
        },
    )
    assert resp.status_code == 400
    assert "does not match" in resp.json()["detail"].lower()


def test_expired_policy_validation(client: TestClient):
    customer = _create_customer(client)
    expired_policy = _create_policy(
        client,
        customer["id"],
        status="expired",
        end_date=date.today() - timedelta(days=10),
    )

    resp = client.post(
        "/api/v1/claims",
        json={
            "claim_number": f"CLM-EXP-{uuid4().hex[:6]}",
            "policy_id": expired_policy["id"],
            "customer_id": customer["id"],
            "incident_date": date.today().isoformat(),
            "description": "Claim on expired policy",
            "claimed_amount": "1000.00",
        },
    )
    assert resp.status_code == 400


def test_document_submission_and_missing_detection(client: TestClient):
    customer = _create_customer(client)
    policy = _create_policy(client, customer["id"], policy_type="motor")

    claim_resp = client.post(
        "/api/v1/claims",
        json={
            "claim_number": f"CLM-DOC-{uuid4().hex[:6]}",
            "policy_id": policy["id"],
            "customer_id": customer["id"],
            "incident_date": date.today().isoformat(),
            "description": "Fender bender",
            "claimed_amount": "2000.00",
        },
    )
    assert claim_resp.status_code == 201
    claim_id = claim_resp.json()["id"]

    doc_resp = client.post(
        f"/api/v1/claims/{claim_id}/documents",
        json={
            "file_name": "police_report.pdf",
            "file_type": "application/pdf",
            "file_path": "/uploads/police_report.pdf",
            "document_type": "police_report",
        },
    )
    assert doc_resp.status_code == 201

    summary_resp = client.get(f"/api/v1/claims/{claim_id}/documents")
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert len(summary["submitted_documents"]) == 1
    assert "police_report" not in summary["missing_documents"]
    assert "repair_estimate" in summary["missing_documents"]
    assert "driver_license" in summary["missing_documents"]
    assert "damage_photo" in summary["missing_documents"]


def test_invalid_claim_status_transition(client: TestClient):
    customer = _create_customer(client)
    policy = _create_policy(client, customer["id"])

    claim_resp = client.post(
        "/api/v1/claims",
        json={
            "claim_number": f"CLM-STAT-{uuid4().hex[:6]}",
            "policy_id": policy["id"],
            "customer_id": customer["id"],
            "incident_date": date.today().isoformat(),
            "description": "Status transition test",
            "claimed_amount": "500.00",
        },
    )
    claim_id = claim_resp.json()["id"]

    # Cannot jump directly from submitted -> settled
    bad_resp = client.patch(
        f"/api/v1/claims/{claim_id}/status",
        json={"status": "settled"},
    )
    assert bad_resp.status_code == 400

    # Valid transition: submitted -> under_review
    ok_resp = client.patch(
        f"/api/v1/claims/{claim_id}/status",
        json={"status": "under_review"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["status"] == "under_review"
