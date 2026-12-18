import hashlib
import io
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.retrieval.vector_store import ChromaVectorStore
from app.core.config import settings
from app.core.database import engine, get_db
from app.main import app
from app.models.policy_document_blob import PolicyDocumentBlob
from app.schemas.customer import CustomerCreate
from app.schemas.policy import PolicyCreate
from app.services.customer_service import CustomerService
from app.services.policy_document_service import PolicyDocumentService
from app.services.policy_service import PolicyService
from app.services.storage import PostgresDocumentStorage, get_document_storage


@pytest.fixture()
def db_session():
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session: Session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, headers={"Authorization": f"Bearer {settings.API_KEY}"}) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _seed_policy(db: Session):
    cust = CustomerService(db).create_customer(
        CustomerCreate(full_name="PG Storage User", email=f"pgst_{uuid4().hex[:8]}@example.com")
    )
    today = date.today()
    return PolicyService(db).create_policy(
        PolicyCreate(
            customer_id=cust.id,
            policy_number=f"POL-PGST-{uuid4().hex[:8]}",
            policy_type="motor",
            status="active",
            coverage_amount=Decimal("50000.00"),
            deductible=Decimal("500.00"),
            premium=Decimal("1200.00"),
            start_date=today - timedelta(days=5),
            end_date=today + timedelta(days=360),
        )
    )


def test_postgres_storage_factory(monkeypatch):
    monkeypatch.setattr(settings, "DOCUMENT_STORAGE_BACKEND", "postgres")
    assert isinstance(get_document_storage(), PostgresDocumentStorage)


@pytest.mark.asyncio
async def test_postgres_storage_crud_integrity_and_download(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    monkeypatch,
):
    monkeypatch.setattr(settings, "DOCUMENT_STORAGE_BACKEND", "postgres")
    policy = _seed_policy(db_session)
    storage = PostgresDocumentStorage(db=db_session)
    vector_store = ChromaVectorStore(persist_directory=str(tmp_path / "chroma"))
    svc = PolicyDocumentService(db=db_session, vector_store=vector_store, storage=storage)

    pdf_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()
    expected_sha = hashlib.sha256(pdf_bytes).hexdigest()

    # 1. Ingest PDF -> stores blob in policy_document_blobs
    doc = await svc.ingest_pdf(
        policy_id=policy.id,
        file=UploadFile(filename="motor_policy_v1.pdf", file=io.BytesIO(pdf_bytes)),
    )
    assert doc.storage_backend == "postgres"
    assert doc.storage_key == str(doc.id)
    assert storage.exists(doc.storage_key) is True
    assert storage.generate_presigned_download_url(doc.storage_key) is None

    blob = db_session.get(PolicyDocumentBlob, doc.id)
    assert blob is not None
    assert blob.sha256 == expected_sha
    assert blob.file_data == pdf_bytes

    # 2. Download endpoint returns original PDF bytes with proper headers
    dl_resp = client.get(f"/api/v1/documents/{doc.id}/download")
    assert dl_resp.status_code == 200
    assert dl_resp.content == pdf_bytes
    assert dl_resp.headers["content-type"].startswith("application/pdf")
    assert "attachment" in dl_resp.headers["content-disposition"]

    # 3. Duplicate upload (409) does not overwrite existing blob
    with pytest.raises(HTTPException) as exc_info:
        await svc.ingest_pdf(
            policy_id=policy.id,
            file=UploadFile(filename="motor_policy_v1.pdf", file=io.BytesIO(pdf_bytes)),
        )
    assert exc_info.value.status_code == 409
    assert storage.exists(doc.storage_key) is True

    # 4. Delete document removes blob
    svc.delete_document(doc.id)
    assert storage.exists(str(doc.id)) is False
    with pytest.raises(FileNotFoundError):
        storage.download(str(doc.id))
