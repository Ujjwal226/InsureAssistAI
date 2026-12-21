from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_refresh_token
from app.models.password_reset_token import PasswordResetToken
from app.models.refresh_token import RefreshToken


def _create_user(client: TestClient) -> str:
    email = f"pwr_{uuid4().hex[:8]}@example.com"
    resp = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "OldPassword123!",
            "full_name": "Reset User",
        },
    )
    assert resp.status_code == 201
    return email


def test_forgot_password_unknown_email_returns_generic_message(client: TestClient):
    resp = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "nonexistent@example.com"},
    )
    assert resp.status_code == 200
    assert "If an account with that email exists" in resp.json()["detail"]


def test_password_recovery_full_flow_and_revokes_refresh_tokens(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    sent_urls: list[str] = []
    monkeypatch.setattr(
        "app.services.email_service.EmailService.send_password_reset_email",
        lambda self, to_email, reset_url: sent_urls.append(reset_url),
    )

    email = _create_user(client)
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "OldPassword123!"},
    )
    assert login_resp.status_code == 200
    user_id = UUID(login_resp.json()["user"]["id"])

    # Request reset
    fp_resp = client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert fp_resp.status_code == 200
    assert len(sent_urls) == 1

    token = parse_qs(urlparse(sent_urls[0]).query)["token"][0]

    # Reset password
    rp_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": token, "new_password": "NewStrongPassword123!"},
    )
    assert rp_resp.status_code == 200

    # All refresh tokens for this user were revoked immediately after reset
    active_rt = (
        db_session.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    assert len(active_rt) == 0

    revoked_rt = (
        db_session.execute(
            select(RefreshToken).where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_not(None),
            )
        )
        .scalars()
        .all()
    )
    assert len(revoked_rt) >= 1

    # Old password fails, new password succeeds
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "OldPassword123!"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "NewStrongPassword123!"},
        ).status_code
        == 200
    )

    # Reusing the same reset token fails
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": token, "new_password": "AnotherPassword123!"},
        ).status_code
        == 400
    )


def test_previous_token_invalidated_and_expired_or_invalid_rejected(
    client: TestClient,
    db_session: Session,
    monkeypatch,
):
    sent_urls: list[str] = []
    monkeypatch.setattr(
        "app.services.email_service.EmailService.send_password_reset_email",
        lambda self, to_email, reset_url: sent_urls.append(reset_url),
    )
    email = _create_user(client)

    client.post("/api/v1/auth/forgot-password", json={"email": email})
    client.post("/api/v1/auth/forgot-password", json={"email": email})
    assert len(sent_urls) == 2

    first_token = parse_qs(urlparse(sent_urls[0]).query)["token"][0]
    second_token = parse_qs(urlparse(sent_urls[1]).query)["token"][0]

    # First token was invalidated
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": first_token, "new_password": "NewStrongPassword123!"},
        ).status_code
        == 400
    )

    # Invalid token rejected
    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": "invalid-token-1234567890", "new_password": "NewStrongPassword123!"},
        ).status_code
        == 400
    )

    # Expired second token rejected
    row = db_session.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == hash_refresh_token(second_token)
        )
    ).scalar_one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    assert (
        client.post(
            "/api/v1/auth/reset-password",
            json={"token": second_token, "new_password": "NewStrongPassword123!"},
        ).status_code
        == 400
    )
