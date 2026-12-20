from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import settings


def _register_and_get_headers(client: TestClient, label: str) -> dict[str, str]:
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
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_unauthenticated_and_api_key_rejected_on_business_routes(client: TestClient):
    from app.main import app

    with TestClient(app) as unauth_client:
        for method, path in [
            ("GET", "/api/v1/customers"),
            ("GET", "/api/v1/policies"),
            ("GET", "/api/v1/claims"),
            ("GET", "/api/v1/documents"),
            ("GET", "/api/v1/escalations"),
            ("POST", "/api/v1/chat/policy-query"),
        ]:
            r_no_auth = unauth_client.request(method, path)
            assert r_no_auth.status_code == 401, f"{method} {path}: {r_no_auth.status_code}"

            # Legacy API_KEY must be rejected
            r_api_key = unauth_client.request(
                method,
                path,
                headers={"Authorization": f"Bearer {settings.API_KEY}"},
            )
            assert r_api_key.status_code == 401, f"{method} {path}: {r_api_key.status_code}"


def test_customer_ownership_isolation_between_two_users(client: TestClient):
    headers_a = _register_and_get_headers(client, "user_a")
    headers_b = _register_and_get_headers(client, "user_b")

    # User A creates a customer
    c_a = client.post(
        "/api/v1/customers",
        json={"full_name": "Customer A", "email": f"ca_{uuid4().hex[:8]}@example.com"},
        headers=headers_a,
    )
    assert c_a.status_code == 201, c_a.text
    cust_a_id = c_a.json()["id"]

    # User A can list and get their customer
    assert len(client.get("/api/v1/customers", headers=headers_a).json()) == 1
    assert client.get(f"/api/v1/customers/{cust_a_id}", headers=headers_a).status_code == 200

    # User B cannot see User A's customer in list or by UUID (404)
    assert client.get("/api/v1/customers", headers=headers_b).json() == []
    assert client.get(f"/api/v1/customers/{cust_a_id}", headers=headers_b).status_code == 404


def test_chat_and_investigation_require_jwt_and_enforce_isolation(client: TestClient):
    headers_a = _register_and_get_headers(client, "user_a")
    r_chat = client.post(
        "/api/v1/chat/policy-query",
        json={"question": "What is the deductible?"},
        headers=headers_a,
    )
    assert r_chat.status_code == 200
    assert r_chat.json()["citations"] == []

    r_inv = client.post(
        f"/api/v1/claims/{uuid4()}/investigate",
        json={"question": "Investigate this claim."},
        headers=headers_a,
    )
    assert r_inv.status_code == 404


def test_policy_claim_document_and_escalation_ownership_isolation(
    client: TestClient,
    db_session,
):
    from datetime import date, timedelta
    from pathlib import Path
    from uuid import UUID

    from app.models.escalation import Escalation

    headers_a = _register_and_get_headers(client, "owner_a")
    headers_b = _register_and_get_headers(client, "owner_b")

    # 1. User A creates Customer + Policy
    cust_a = client.post(
        "/api/v1/customers",
        json={"full_name": "Owner A", "email": f"oa_{uuid4().hex[:8]}@example.com"},
        headers=headers_a,
    ).json()

    today = date.today()
    pol_payload = {
        "customer_id": cust_a["id"],
        "policy_number": f"POL-35A-{uuid4().hex[:8]}",
        "policy_type": "motor",
        "status": "active",
        "coverage_amount": "50000.00",
        "deductible": "500.00",
        "premium": "1200.00",
        "start_date": today.isoformat(),
        "end_date": (today + timedelta(days=365)).isoformat(),
    }
    pol_a = client.post("/api/v1/policies", json=pol_payload, headers=headers_a)
    assert pol_a.status_code == 201, pol_a.text
    pol_a_id = pol_a.json()["id"]

    # User B cannot create policy for User A's customer, list it, or get it
    assert (
        client.post(
            "/api/v1/policies",
            json={**pol_payload, "policy_number": f"POL-35B-{uuid4().hex[:8]}"},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert client.get("/api/v1/policies", headers=headers_b).json() == []
    assert client.get(f"/api/v1/policies/{pol_a_id}", headers=headers_b).status_code == 404

    # 2. User A creates Claim
    claim_payload = {
        "claim_number": f"CLM-35A-{uuid4().hex[:8]}",
        "customer_id": cust_a["id"],
        "policy_id": pol_a_id,
        "incident_date": today.isoformat(),
        "claimed_amount": "2500.00",
        "description": "Minor bumper damage",
    }
    clm_a = client.post("/api/v1/claims", json=claim_payload, headers=headers_a)
    assert clm_a.status_code == 201, clm_a.text
    clm_a_id = clm_a.json()["id"]

    # User B cannot create claim for User A's policy/customer, list, get, or update status
    assert (
        client.post(
            "/api/v1/claims",
            json={**claim_payload, "claim_number": f"CLM-35B-{uuid4().hex[:8]}"},
            headers=headers_b,
        ).status_code
        == 404
    )
    assert client.get("/api/v1/claims", headers=headers_b).json() == []
    assert client.get(f"/api/v1/claims/{clm_a_id}", headers=headers_b).status_code == 404
    assert (
        client.patch(
            f"/api/v1/claims/{clm_a_id}/status",
            json={"status": "under_review"},
            headers=headers_b,
        ).status_code
        == 404
    )

    # 3. Claim Documents isolation
    doc_payload = {
        "file_name": "report.pdf",
        "file_type": "application/pdf",
        "file_path": "/uploads/claims/report.pdf",
        "document_type": "police_report",
    }
    assert (
        client.post(
            f"/api/v1/claims/{clm_a_id}/documents",
            json=doc_payload,
            headers=headers_a,
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/claims/{clm_a_id}/documents",
            json=doc_payload,
            headers=headers_b,
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/v1/claims/{clm_a_id}/documents",
            headers=headers_b,
        ).status_code
        == 404
    )

    # 4. Policy Documents upload/list/get/status/download/delete isolation
    pdf_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()
    assert (
        client.post(
            "/api/v1/documents/upload",
            data={"policy_id": pol_a_id, "version": "1"},
            files={"file": ("motor_policy_v1.pdf", pdf_bytes, "application/pdf")},
            headers=headers_b,
        ).status_code
        == 404
    )
    up_a = client.post(
        "/api/v1/documents/upload",
        data={"policy_id": pol_a_id, "version": "1"},
        files={"file": ("motor_policy_v1.pdf", pdf_bytes, "application/pdf")},
        headers=headers_a,
    )
    assert up_a.status_code == 201, up_a.text
    pdoc_id = up_a.json()["id"]

    assert client.get("/api/v1/documents", headers=headers_b).json() == []
    assert client.get(f"/api/v1/documents/{pdoc_id}", headers=headers_b).status_code == 404
    assert (
        client.get(f"/api/v1/documents/{pdoc_id}/status", headers=headers_b).status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/documents/{pdoc_id}/download", headers=headers_b).status_code
        == 404
    )
    assert client.delete(f"/api/v1/documents/{pdoc_id}", headers=headers_b).status_code == 404

    # 5. Escalations isolation
    esc = Escalation(
        claim_id=UUID(clm_a_id),
        reason="Missing driver license",
        priority="medium",
        status="open",
    )
    db_session.add(esc)
    db_session.commit()
    db_session.refresh(esc)

    assert len(client.get("/api/v1/escalations", headers=headers_a).json()) == 1
    assert client.get(f"/api/v1/escalations/{esc.id}", headers=headers_a).status_code == 200
    assert client.get("/api/v1/escalations", headers=headers_b).json() == []
    assert client.get(f"/api/v1/escalations/{esc.id}", headers=headers_b).status_code == 404
