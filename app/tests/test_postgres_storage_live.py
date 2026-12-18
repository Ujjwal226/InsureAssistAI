import hashlib
import os
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.main import app
from app.models.customer import Customer
from app.models.policy import Policy
from app.models.policy_document import PolicyDocument
from app.models.policy_document_blob import PolicyDocumentBlob
from app.services.storage import PostgresDocumentStorage

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_POSTGRES_STORAGE_TESTS", "").lower() != "true",
    reason="Set RUN_LIVE_POSTGRES_STORAGE_TESTS=true to run live PostgreSQL BYTEA storage tests.",
)


def test_live_postgres_bytea_storage_and_download(monkeypatch):
    monkeypatch.setattr(settings, "DOCUMENT_STORAGE_BACKEND", "postgres")
    eng = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
    SessionFactory = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    customer_id = uuid4()
    policy_id = uuid4()
    doc_id = uuid4()
    rollback_doc_id = uuid4()

    pdf_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()
    expected_sha = hashlib.sha256(pdf_bytes).hexdigest()

    try:
        # Setup dedicated test customer, policy, and policy_document
        s1 = SessionFactory()
        try:
            s1.add(
                Customer(
                    id=customer_id,
                    full_name="Live BYTEA Test",
                    email=f"live_bytea_{uuid4().hex[:8]}@example.com",
                )
            )
            today = date.today()
            s1.add(
                Policy(
                    id=policy_id,
                    customer_id=customer_id,
                    policy_number=f"POL-BYTEA-{uuid4().hex[:8]}",
                    policy_type="motor",
                    status="active",
                    coverage_amount=Decimal("50000.00"),
                    deductible=Decimal("500.00"),
                    premium=Decimal("1200.00"),
                    start_date=today,
                    end_date=today + timedelta(days=365),
                )
            )
            s1.add(
                PolicyDocument(
                    id=doc_id,
                    policy_id=policy_id,
                    file_name="motor_policy_v1.pdf",
                    file_hash=expected_sha,
                    mime_type="application/pdf",
                    file_size=len(pdf_bytes),
                    version=1,
                    status="completed",
                    storage_backend="postgres",
                    storage_key=str(doc_id),
                )
            )
            s1.commit()
        finally:
            s1.close()

        # 1. Upload via PostgresDocumentStorage
        storage = PostgresDocumentStorage(session_factory=SessionFactory)
        storage.upload(str(doc_id), pdf_bytes, "application/pdf")

        # 2-6. Verify row, BYTEA size, new session retrieval, bytes match, SHA-256
        s2 = SessionFactory()
        try:
            blob = s2.get(PolicyDocumentBlob, doc_id)
            assert blob is not None
            assert blob.file_size == len(pdf_bytes)
            assert blob.sha256 == expected_sha
        finally:
            s2.close()

        # 7. exists() and download() through fresh storage instance
        fresh_storage = PostgresDocumentStorage(session_factory=SessionFactory)
        assert fresh_storage.exists(str(doc_id)) is True
        downloaded = fresh_storage.download(str(doc_id))
        assert downloaded == pdf_bytes
        assert hashlib.sha256(downloaded).hexdigest() == expected_sha

        # 8. FastAPI download endpoint
        with TestClient(app, headers={"Authorization": f"Bearer {settings.API_KEY}"}) as client:
            resp = client.get(f"/api/v1/documents/{doc_id}/download")
            assert resp.status_code == 200
            assert resp.content == pdf_bytes
            assert resp.headers["content-type"].startswith("application/pdf")

        # 9. Rollback test: failed transaction does not leave a blob
        s3 = SessionFactory()
        try:
            s3.add(
                PolicyDocumentBlob(
                    document_id=rollback_doc_id,
                    file_data=pdf_bytes,
                    sha256=expected_sha,
                    content_type="application/pdf",
                    file_size=len(pdf_bytes),
                )
            )
            s3.rollback()
        finally:
            s3.close()
        assert fresh_storage.exists(str(rollback_doc_id)) is False

        # 10-11. Delete removes blob; exists() -> False; missing blob -> FileNotFoundError
        fresh_storage.delete(str(doc_id))
        assert fresh_storage.exists(str(doc_id)) is False
        with pytest.raises(FileNotFoundError):
            fresh_storage.download(str(doc_id))

    finally:
        # Guaranteed cleanup of dedicated test records only
        sc = SessionFactory()
        try:
            sc.execute(text("DELETE FROM policy_document_blobs WHERE document_id = :id"), {"id": doc_id})
            sc.execute(text("DELETE FROM policy_documents WHERE id = :id"), {"id": doc_id})
            sc.execute(text("DELETE FROM policies WHERE id = :id"), {"id": policy_id})
            sc.execute(text("DELETE FROM customers WHERE id = :id"), {"id": customer_id})
            sc.commit()
        finally:
            sc.close()
        eng.dispose()
