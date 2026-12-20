import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_db
from app.core.security import (
    REFRESH_COOKIE_NAME,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
)
from app.main import app
from app.models.refresh_token import RefreshToken
from app.models.user import User

TRUSTED_HEADERS = {
    "X-Requested-With": "XMLHttpRequest",
    "Origin": "http://localhost:5173",
}


def _register_and_login(client: TestClient) -> tuple[str, str]:
    email = f"rt_{uuid4().hex[:8]}@example.com"
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Refresh User",
        },
    )
    assert reg.status_code == 201, reg.text
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    assert login.status_code == 200, login.text
    cookie = login.cookies.get(REFRESH_COOKIE_NAME)
    assert cookie is not None
    return email, cookie


def test_refresh_cookie_attributes(client: TestClient):
    email = f"rt_attr_{uuid4().hex[:8]}@example.com"
    client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "StrongPassword123!",
            "full_name": "Attr User",
        },
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": "StrongPassword123!"},
    )
    set_cookie = login.headers.get("set-cookie", "")
    assert REFRESH_COOKIE_NAME in set_cookie
    assert "HttpOnly" in set_cookie
    assert "Path=/api/v1/auth" in set_cookie
    assert "SameSite=lax" in set_cookie


def test_refresh_rotates_token_and_preserves_family(client: TestClient, db_session: Session):
    _, first_cookie = _register_and_login(client)
    first_hash = hash_refresh_token(first_cookie)

    resp = client.post("/api/v1/auth/refresh", headers=TRUSTED_HEADERS)
    assert resp.status_code == 200, resp.text
    second_cookie = resp.cookies.get(REFRESH_COOKIE_NAME)
    assert second_cookie is not None
    assert second_cookie != first_cookie

    old_row = db_session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == first_hash)
    ).scalar_one()
    new_row = db_session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(second_cookie))
    ).scalar_one()

    assert old_row.revoked_at is not None
    assert old_row.replaced_by_id == new_row.id
    assert new_row.family_id == old_row.family_id
    assert new_row.revoked_at is None


def test_refresh_reuse_revokes_entire_family(client: TestClient, db_session: Session):
    _, first_cookie = _register_and_login(client)

    rot = client.post("/api/v1/auth/refresh", headers=TRUSTED_HEADERS)
    assert rot.status_code == 200
    second_cookie = rot.cookies.get(REFRESH_COOKIE_NAME)
    assert second_cookie is not None

    client.cookies.set(REFRESH_COOKIE_NAME, first_cookie)
    replay = client.post("/api/v1/auth/refresh", headers=TRUSTED_HEADERS)
    assert replay.status_code == 401

    second_row = db_session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(second_cookie))
    ).scalar_one()
    assert second_row.revoked_at is not None


def test_refresh_and_logout_require_csrf_and_trusted_origin(client: TestClient):
    _register_and_login(client)

    # Missing CSRF header
    assert client.post("/api/v1/auth/refresh").status_code == 403
    assert client.post("/api/v1/auth/logout").status_code == 403

    # Untrusted Origin
    bad_origin = {"X-Requested-With": "XMLHttpRequest", "Origin": "https://evil.example.com"}
    assert client.post("/api/v1/auth/refresh", headers=bad_origin).status_code == 403
    assert client.post("/api/v1/auth/logout", headers=bad_origin).status_code == 403


def test_expired_refresh_token_rejected(client: TestClient, db_session: Session):
    _, cookie = _register_and_login(client)
    row = db_session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(cookie))
    ).scalar_one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()

    resp = client.post("/api/v1/auth/refresh", headers=TRUSTED_HEADERS)
    assert resp.status_code == 401


def test_logout_revokes_family(client: TestClient, db_session: Session):
    _, cookie = _register_and_login(client)
    resp = client.post("/api/v1/auth/logout", headers=TRUSTED_HEADERS)
    assert resp.status_code == 200

    row = db_session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_refresh_token(cookie))
    ).scalar_one()
    assert row.revoked_at is not None


def test_concurrent_refresh_cannot_rotate_twice(test_engine):
    SessionFactory = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)
    raw_cookie = generate_refresh_token()
    family_id = uuid4()
    user_id = None

    with SessionFactory() as seed_db:
        user = User(
            email=f"rt_conc_{uuid4().hex[:8]}@example.com",
            hashed_password=hash_password("StrongPassword123!"),
            full_name="Concurrent User",
            role="user",
            is_active=True,
            is_verified=True,
        )
        seed_db.add(user)
        seed_db.flush()
        user_id = user.id

        seed_db.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_refresh_token(raw_cookie),
                family_id=family_id,
                expires_at=datetime.now(timezone.utc) + timedelta(days=7),
            )
        )
        seed_db.commit()

    def _override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    prev_override = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = _override_get_db
    barrier = threading.Barrier(2)

    def _do_refresh():
        with TestClient(app) as c:
            c.cookies.set(REFRESH_COOKIE_NAME, raw_cookie)
            barrier.wait(timeout=10)
            return c.post("/api/v1/auth/refresh", headers=TRUSTED_HEADERS).status_code

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: _do_refresh(), range(2)))

        assert results.count(200) == 1
        assert results.count(401) == 1

        with SessionFactory() as verify_db:
            family_tokens = (
                verify_db.execute(
                    select(RefreshToken).where(RefreshToken.family_id == family_id)
                )
                .scalars()
                .all()
            )
            assert len(family_tokens) == 2
            assert all(t.revoked_at is not None for t in family_tokens)
    finally:
        if prev_override is not None:
            app.dependency_overrides[get_db] = prev_override
        else:
            app.dependency_overrides.pop(get_db, None)

        if user_id is not None:
            with SessionFactory() as cleanup_db:
                u = cleanup_db.get(User, user_id)
                if u is not None:
                    cleanup_db.delete(u)
                    cleanup_db.commit()
