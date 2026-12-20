import os
import uuid
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine.url import make_url
from sqlalchemy.orm import Session, sessionmaker

import app.core.database as app_db
from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.main import _rate_buckets, app
from app.models.user import User


def _get_validated_test_db_url() -> str:
    test_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not test_url:
        pytest.skip(
            "TEST_DATABASE_URL is not set. Refusing to fall back to production DATABASE_URL."
        )

    prod_url = os.environ.get("DATABASE_URL", "").strip()
    if prod_url and test_url == prod_url:
        raise RuntimeError(
            "TEST_DATABASE_URL must not match DATABASE_URL."
        )

    parsed = make_url(test_url)
    host = (parsed.host or "").lower()
    if "neon.tech" in host and os.environ.get("ALLOW_LIVE_NEON_TESTS") != "1":
        raise RuntimeError(
            "Refusing to run tests against a Neon host without ALLOW_LIVE_NEON_TESTS=1."
        )

    return test_url


@pytest.fixture(scope="session")
def test_engine():
    test_url = _get_validated_test_db_url()
    engine = create_engine(test_url, pool_pre_ping=True)
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> Generator[None, None, None]:
    _rate_buckets.clear()
    yield
    _rate_buckets.clear()


@pytest.fixture()
def db_session(test_engine) -> Generator[Session, None, None]:
    connection = test_engine.connect()
    transaction = connection.begin()
    TestingSessionLocal = sessionmaker(
        bind=connection,
        autoflush=False,
        autocommit=False,
        join_transaction_mode="create_savepoint",
    )
    original_session_local = app_db.SessionLocal
    app_db.SessionLocal = TestingSessionLocal
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        app_db.SessionLocal = original_session_local
        transaction.rollback()
        connection.close()


@pytest.fixture()
def test_user(db_session: Session) -> User:
    user = User(
        email=f"testuser-{uuid.uuid4().hex[:8]}@example.com",
        hashed_password="$argon2id$v=19$m=65536,t=3,p=4$testplaceholderhash",
        full_name="Test User",
        role="user",
        is_active=True,
        is_verified=True,
    )
    db_session.add(user)
    db_session.flush()
    return user


@pytest.fixture()
def client(db_session: Session, test_user: User) -> Generator[TestClient, None, None]:
    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    token = create_access_token(user_id=test_user.id)
    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(
            app,
            headers={"Authorization": f"Bearer {token}"},
        ) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
