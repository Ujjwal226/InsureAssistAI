import json
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, settings
from app.main import app


def test_health_endpoints_remain_public():
    with TestClient(app) as client:
        r1 = client.get("/api/v1/health")
        assert r1.status_code == 200
        r2 = client.get("/api/v1/health/ready")
        assert r2.status_code in (200, 503)  # Publicly reachable without auth


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/api/v1/customers"),
        ("POST", "/api/v1/customers"),
        ("GET", "/api/v1/policies"),
        ("POST", "/api/v1/policies"),
        ("GET", "/api/v1/claims"),
        ("POST", "/api/v1/claims"),
        ("POST", f"/api/v1/claims/{uuid4()}/investigate"),
        ("GET", "/api/v1/escalations"),
        ("GET", "/api/v1/documents"),
        ("POST", "/api/v1/documents/upload"),
        ("GET", f"/api/v1/documents/{uuid4()}/download"),
        ("DELETE", f"/api/v1/documents/{uuid4()}"),
        ("POST", "/api/v1/chat/policy-query"),
    ],
)
def test_protected_endpoints_reject_missing_and_invalid_api_key(method: str, path: str, monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "test-secret-key-123")
    with TestClient(app) as client:
        # Missing key -> 401 with WWW-Authenticate: Bearer
        resp_missing = client.request(method, path)
        assert resp_missing.status_code == 401
        assert resp_missing.headers.get("www-authenticate") == "Bearer"
        assert "test-secret-key-123" not in resp_missing.text

        # Invalid key -> 401
        resp_invalid = client.request(
            method,
            path,
            headers={"Authorization": "Bearer wrong-key"},
        )
        assert resp_invalid.status_code == 401
        assert resp_invalid.headers.get("www-authenticate") == "Bearer"
        assert "test-secret-key-123" not in resp_invalid.text


def test_valid_api_key_allows_access(monkeypatch):
    """Legacy API_KEY must be rejected (401) on JWT-protected business routes."""
    monkeypatch.setattr(settings, "API_KEY", "test-secret-key-123")
    with TestClient(app) as client:
        resp = client.get(
            "/api/v1/customers",
            headers={"Authorization": "Bearer test-secret-key-123"},
        )
        assert resp.status_code == 401
        assert "test-secret-key-123" not in resp.text


def test_openapi_has_bearer_scheme_without_exposing_key(monkeypatch):
    monkeypatch.setattr(settings, "API_KEY", "test-secret-key-123")
    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()
        assert "HTTPBearer" in schema.get("components", {}).get("securitySchemes", {})
        assert "test-secret-key-123" not in json.dumps(schema)


def test_production_startup_requires_secure_api_key():
    with pytest.raises(ValueError, match="API_KEY"):
        Settings(
            APP_ENV="production",
            DATABASE_URL="postgresql://user:pass@localhost/db",
            GROQ_API_KEY="gsk_test",
            JWT_SECRET="jwt_test",
            API_KEY="dev-local-api-key",
        )

    # Development configuration remains usable
    dev_settings = Settings(
        _env_file=None,
        APP_ENV="development",
        DATABASE_URL="postgresql://user:pass@localhost/db",
        GROQ_API_KEY="gsk_test",
        JWT_SECRET="jwt_test",
    )
    assert dev_settings.API_KEY == "dev-local-api-key"
