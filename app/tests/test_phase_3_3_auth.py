from datetime import timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import create_access_token, decode_access_token
from app.main import app
from app.models.user import User


@pytest.fixture()
def auth_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = TestingSession()

    def override_get_db():
        yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, session

    app.dependency_overrides.clear()
    session.close()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_register_normalizes_email_and_hashes_password(auth_client):
    client, db = auth_client
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "  Alice.Example@Company.COM  ",
            "password": "StrongPassword123!",
            "full_name": "Alice Example",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["email"] == "alice.example@company.com"
    assert "hashed_password" not in data

    user = db.execute(
        select(User).where(User.email == "alice.example@company.com")
    ).scalar_one()
    assert user.hashed_password.startswith("$argon2id$")


def test_register_duplicate_email_returns_409(auth_client):
    client, _ = auth_client
    payload = {
        "email": "dup@example.com",
        "password": "StrongPassword123!",
        "full_name": "Dup User",
    }
    assert client.post("/api/v1/auth/register", json=payload).status_code == 201
    resp = client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 409


def test_login_returns_valid_jwt_access_token(auth_client):
    client, _ = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "login@example.com",
            "password": "StrongPassword123!",
            "full_name": "Login User",
        },
    )
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "LOGIN@example.com", "password": "StrongPassword123!"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == 900

    claims = decode_access_token(body["access_token"])
    assert claims["sub"] == body["user"]["id"]
    assert claims["type"] == "access"
    assert "jti" in claims
    assert "iat" in claims
    assert "exp" in claims


def test_login_invalid_credentials_returns_401(auth_client):
    client, _ = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "valid@example.com",
            "password": "StrongPassword123!",
            "full_name": "Valid User",
        },
    )
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "valid@example.com", "password": "WrongPassword!"},
    )
    assert resp.status_code == 401


def test_me_endpoint_rejects_malformed_expired_and_api_key(auth_client):
    client, db = auth_client
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "me@example.com",
            "password": "StrongPassword123!",
            "full_name": "Me User",
        },
    ).json()

    # Valid JWT works
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "me@example.com", "password": "StrongPassword123!"},
    ).json()
    ok = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login['access_token']}"},
    )
    assert ok.status_code == 200
    assert ok.json()["id"] == reg["id"]

    # Malformed JWT -> 401
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer not-a-jwt"},
        ).status_code
        == 401
    )

    # Legacy API_KEY -> 401 (no fallback)
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {settings.API_KEY}"},
        ).status_code
        == 401
    )

    # Expired JWT -> 401
    user = db.execute(select(User).where(User.email == "me@example.com")).scalar_one()
    expired = create_access_token(user.id, expires_delta=timedelta(minutes=-1))
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired}"},
        ).status_code
        == 401
    )

    # Wrong token type -> 401
    wrong_type = jwt.encode(
        {
            "sub": str(user.id),
            "jti": "jti-1",
            "iat": 1700000000,
            "exp": 9999999999,
            "type": "refresh",
        },
        settings.JWT_SECRET,
        algorithm="HS256",
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {wrong_type}"},
        ).status_code
        == 401
    )


def test_inactive_user_rejected_on_login_and_me(auth_client):
    client, db = auth_client
    client.post(
        "/api/v1/auth/register",
        json={
            "email": "inactive@example.com",
            "password": "StrongPassword123!",
            "full_name": "Inactive User",
        },
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "inactive@example.com", "password": "StrongPassword123!"},
    ).json()

    user = db.execute(select(User).where(User.email == "inactive@example.com")).scalar_one()
    user.is_active = False
    db.commit()

    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "inactive@example.com", "password": "StrongPassword123!"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {login['access_token']}"},
        ).status_code
        == 403
    )


def test_verify_password_handles_malformed_hash():
    from app.core.security import verify_password

    assert verify_password("StrongPassword123!", "not-a-valid-argon2-hash") is False


def test_register_handles_integrity_error_cleanly(auth_client, monkeypatch):
    from sqlalchemy.exc import IntegrityError

    client, db = auth_client

    def _raise_integrity_error():
        raise IntegrityError("INSERT", {}, Exception("unique violation"))

    monkeypatch.setattr(db, "commit", _raise_integrity_error)
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": "race@example.com",
            "password": "StrongPassword123!",
            "full_name": "Race User",
        },
    )
    assert resp.status_code == 409
    assert resp.json()["detail"] == "An account with this email already exists."
