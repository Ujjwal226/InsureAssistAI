from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User


def test_postgres_register_persists_user(client: TestClient, db_session: Session):
    email = f"pg_reg_{uuid4().hex[:8]}@example.com"
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"  {email.upper()}  ",
            "password": "StrongPassword123!",
            "full_name": "PG Reg User",
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["email"] == email
    assert "hashed_password" not in data

    user = db_session.execute(select(User).where(User.email == email)).scalar_one()
    assert user.hashed_password.startswith("$argon2id$")


def test_postgres_duplicate_email_returns_409(client: TestClient, test_user: User):
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": test_user.email,
            "password": "StrongPassword123!",
            "full_name": "Duplicate User",
        },
    )
    assert resp.status_code == 409


def test_postgres_login_and_me_validation(client: TestClient):
    email = f"pg_login_{uuid4().hex[:8]}@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "PG Login User",
        },
    )
    assert reg.status_code == 201

    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]

    me = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 200
    assert me.json()["email"] == email


def test_postgres_inactive_user_rejected(client: TestClient, db_session: Session):
    email = f"pg_inactive_{uuid4().hex[:8]}@example.com"
    client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "PG Inactive User",
        },
    )
    token = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    ).json()["access_token"]

    user = db_session.execute(select(User).where(User.email == email)).scalar_one()
    user.is_active = False
    db_session.commit()

    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "StrongPassword123!"},
        ).status_code
        == 403
    )
    assert (
        client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        ).status_code
        == 403
    )


def test_postgres_integrity_error_rollback_keeps_session_usable(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    def _raise_integrity_error():
        raise IntegrityError("INSERT", {}, Exception("unique violation"))

    monkeypatch.setattr(db_session, "commit", _raise_integrity_error)
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"pg_race_{uuid4().hex[:8]}@example.com",
            "password": "StrongPassword123!",
            "full_name": "PG Race User",
        },
    )
    assert resp.status_code == 409

    # Verify session remains usable after rollback
    count = db_session.execute(select(User)).scalars().all()
    assert isinstance(count, list)
