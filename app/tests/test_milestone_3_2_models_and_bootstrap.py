import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base
from app.models.customer import Customer
from app.models.refresh_token import RefreshToken
from app.models.user import User
from scripts.bootstrap_owner import bootstrap_owner


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as session:
        yield session
    Base.metadata.drop_all(bind=engine)


def test_user_creation(db_session: Session):
    user = User(
        email="owner@example.com",
        hashed_password="$argon2id$v=19$m=65536,t=3,p=4$dummyhash",
        full_name="Owner One",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)

    assert user.id is not None
    assert user.role == "user"
    assert user.is_active is True
    assert user.is_verified is False


def test_unique_email_constraint(db_session: Session):
    u1 = User(email="dup@example.com", hashed_password="h1", full_name="A")
    u2 = User(email="dup@example.com", hashed_password="h2", full_name="B")
    db_session.add(u1)
    db_session.commit()

    db_session.add(u2)
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_refresh_token_creation_and_unique_hash(db_session: Session):
    user = User(email="rt@example.com", hashed_password="h1", full_name="RT User")
    db_session.add(user)
    db_session.commit()

    token_hash = hashlib.sha256(b"secret-refresh-token").hexdigest()
    family_id = uuid.uuid4()
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)

    rt1 = RefreshToken(
        user_id=user.id,
        token_hash=token_hash,
        family_id=family_id,
        expires_at=expires_at,
    )
    db_session.add(rt1)
    db_session.commit()

    assert rt1.id is not None
    assert rt1.user.id == user.id

    rt2 = RefreshToken(
        user_id=user.id,
        token_hash=token_hash,
        family_id=family_id,
        expires_at=expires_at,
    )
    db_session.add(rt2)
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_customer_ownership_relationship(db_session: Session):
    user = User(email="custowner@example.com", hashed_password="h", full_name="Owner")
    db_session.add(user)
    db_session.flush()

    customer = Customer(
        user_id=user.id,
        full_name="Jane Doe",
        email="jane@example.com",
    )
    db_session.add(customer)
    db_session.commit()
    db_session.refresh(user)

    assert customer.user is not None
    assert customer.user.id == user.id
    assert len(user.customers) == 1
    assert user.customers[0].id == customer.id


def test_bootstrap_creates_user_assigns_customers_and_is_idempotent(db_session: Session):
    other_user = User(email="other@example.com", hashed_password="h", full_name="Other")
    db_session.add(other_user)
    db_session.flush()

    unassigned = Customer(full_name="Unassigned", email="unassigned@example.com", user_id=None)
    owned = Customer(full_name="Owned", email="owned@example.com", user_id=other_user.id)
    db_session.add_all([unassigned, owned])
    db_session.commit()

    res1 = bootstrap_owner(
        db=db_session,
        email="Admin@Example.com",
        password="StrongPassword123!",
    )
    assert res1["user_created"] is True
    assert res1["assigned_customers"] == 1

    db_session.refresh(unassigned)
    db_session.refresh(owned)
    assert str(unassigned.user_id) == res1["user_id"]
    assert owned.user_id == other_user.id

    # Repeated bootstrap must not duplicate user or overwrite existing ownership
    res2 = bootstrap_owner(
        db=db_session,
        email="admin@example.com",
        password="StrongPassword123!",
    )
    assert res2["user_created"] is False
    assert res2["assigned_customers"] == 0
    assert res2["user_id"] == res1["user_id"]


def test_migration_b_refuses_null_customer_ownership(monkeypatch: pytest.MonkeyPatch):
    import importlib

    mig_b = importlib.import_module(
        "migrations.versions.b2c3d4e5f6a7_enforce_customer_user_id_not_null"
    )
    mock_conn = MagicMock()
    mock_conn.execute.return_value.scalar_one.return_value = 2
    monkeypatch.setattr(mig_b.op, "get_bind", lambda: mock_conn)

    with pytest.raises(RuntimeError, match="2 customer\\(s\\) still have NULL user_id"):
        mig_b.upgrade()


def test_bootstrap_with_empty_customers_table(db_session: Session):
    res = bootstrap_owner(
        db=db_session,
        email="empty@example.com",
        password="StrongPassword123!",
    )
    assert res["user_created"] is True
    assert res["assigned_customers"] == 0


def test_bootstrap_rejects_short_password(db_session: Session):
    with pytest.raises(ValueError, match="at least 8 characters"):
        bootstrap_owner(db=db_session, email="short@example.com", password="short")


def test_bootstrap_rejects_invalid_email(db_session: Session):
    with pytest.raises(ValueError, match="valid BOOTSTRAP_USER_EMAIL"):
        bootstrap_owner(db=db_session, email="not-an-email", password="StrongPassword123!")


def test_migration_b_succeeds_when_no_null_customers(monkeypatch: pytest.MonkeyPatch):
    import importlib

    mig_b = importlib.import_module(
        "migrations.versions.b2c3d4e5f6a7_enforce_customer_user_id_not_null"
    )
    mock_conn = MagicMock()
    mock_conn.execute.return_value.scalar_one.return_value = 0
    mock_alter = MagicMock()
    monkeypatch.setattr(mig_b.op, "get_bind", lambda: mock_conn)
    monkeypatch.setattr(mig_b.op, "alter_column", mock_alter)

    mig_b.upgrade()
    mock_alter.assert_called_once_with("customers", "user_id", nullable=False)
