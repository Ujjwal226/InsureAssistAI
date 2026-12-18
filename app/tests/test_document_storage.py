import io
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import HTTPException, UploadFile
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.retrieval.vector_store import ChromaVectorStore
from app.core.config import settings
from app.core.database import engine, get_db
from app.main import app
from app.models.policy_document import PolicyDocument
from app.schemas.customer import CustomerCreate
from app.schemas.policy import PolicyCreate
from app.services.customer_service import CustomerService
from app.services.policy_document_service import PolicyDocumentService
from app.services.policy_service import PolicyService
from app.services.storage import CloudflareR2Storage, LocalStorage, get_document_storage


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
        CustomerCreate(full_name="Storage Test", email=f"st_{uuid4().hex[:8]}@example.com")
    )
    today = date.today()
    return PolicyService(db).create_policy(
        PolicyCreate(
            customer_id=cust.id,
            policy_number=f"POL-ST-{uuid4().hex[:8]}",
            policy_type="motor",
            status="active",
            coverage_amount=Decimal("50000.00"),
            deductible=Decimal("500.00"),
            premium=Decimal("1200.00"),
            start_date=today - timedelta(days=5),
            end_date=today + timedelta(days=360),
        )
    )


def test_local_storage_crud(tmp_path: Path):
    storage = LocalStorage(base_directory=str(tmp_path / "uploads"))
    key = "pol1/v1/doc1.pdf"

    assert storage.exists(key) is False
    storage.upload(key, b"%PDF-1.4 test", "application/pdf")
    assert storage.exists(key) is True
    assert storage.download(key) == b"%PDF-1.4 test"
    assert storage.generate_presigned_download_url(key) is None

    storage.delete(key)
    assert storage.exists(key) is False


def test_r2_storage_with_mocked_s3():
    mock_s3 = MagicMock()
    mock_s3.get_object.return_value = {"Body": io.BytesIO(b"%PDF-1.4 r2")}
    mock_s3.generate_presigned_url.return_value = "https://r2.example.com/presigned?sig=abc"

    r2 = CloudflareR2Storage(
        bucket_name="test-bucket",
        endpoint_url="https://acc.r2.cloudflarestorage.com",
        access_key_id="ak",
        secret_access_key="sk",
        s3_client=mock_s3,
    )
    r2.upload("k1.pdf", b"%PDF-1.4 r2")
    mock_s3.put_object.assert_called_once()

    assert r2.download("k1.pdf") == b"%PDF-1.4 r2"
    assert r2.exists("k1.pdf") is True
    assert r2.generate_presigned_download_url("k1.pdf", expires_in=120) == "https://r2.example.com/presigned?sig=abc"

    r2.delete("k1.pdf")
    mock_s3.delete_object.assert_called_once_with(Bucket="test-bucket", Key="k1.pdf")


def test_storage_factory_selection(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(settings, "DOCUMENT_STORAGE_BACKEND", "local")
    monkeypatch.setattr(settings, "DOCUMENT_STORAGE_LOCAL_DIRECTORY", str(tmp_path))
    assert isinstance(get_document_storage(), LocalStorage)

    monkeypatch.setattr(settings, "DOCUMENT_STORAGE_BACKEND", "r2")
    assert isinstance(get_document_storage(), CloudflareR2Storage)


@pytest.mark.asyncio
async def test_ingestion_cleanup_duplicate_and_deletion(db_session: Session, tmp_path: Path):
    policy = _seed_policy(db_session)
    storage = LocalStorage(base_directory=str(tmp_path / "uploads"))
    vector_store = ChromaVectorStore(persist_directory=str(tmp_path / "chroma"))
    svc = PolicyDocumentService(db=db_session, vector_store=vector_store, storage=storage)

    pdf_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()
    doc = await svc.ingest_pdf(
        policy_id=policy.id,
        file=UploadFile(filename="motor_policy_v1.pdf", file=io.BytesIO(pdf_bytes)),
    )
    assert doc.storage_backend == "local"
    assert doc.storage_key is not None
    assert storage.exists(doc.storage_key) is True

    # Duplicate upload (409) must NOT delete existing stored object
    with pytest.raises(HTTPException) as exc_info:
        await svc.ingest_pdf(
            policy_id=policy.id,
            file=UploadFile(filename="motor_policy_v1.pdf", file=io.BytesIO(pdf_bytes)),
        )
    assert exc_info.value.status_code == 409
    assert storage.exists(doc.storage_key) is True

    # Failed ingestion after upload must clean up uploaded object
    bad_bytes = b"%PDF-1.4 invalid-corrupt-body"
    with pytest.raises(HTTPException):
        await svc.ingest_pdf(
            policy_id=policy.id,
            file=UploadFile(filename="corrupt.pdf", file=io.BytesIO(bad_bytes)),
        )
    assert len(list((tmp_path / "uploads").rglob("*.pdf"))) == 1  # Only the valid one remains

    # Deletion removes stored object
    stored_key = doc.storage_key
    svc.delete_document(doc.id)
    assert storage.exists(stored_key) is False


def test_legacy_record_and_download_endpoint(client: TestClient, db_session: Session, tmp_path: Path, monkeypatch):
    policy = _seed_policy(db_session)
    legacy = PolicyDocument(
        policy_id=policy.id,
        file_name="legacy.pdf",
        file_hash="0" * 64,
        mime_type="application/pdf",
        file_size=123,
        version=1,
        status="completed",
        storage_backend=None,
        storage_key=None,
    )
    db_session.add(legacy)
    db_session.flush()

    # Legacy record download -> 404
    resp_legacy = client.get(f"/api/v1/documents/{legacy.id}/download")
    assert resp_legacy.status_code == 404

    # Legacy record deletion succeeds without error
    del_resp = client.delete(f"/api/v1/documents/{legacy.id}")
    assert del_resp.status_code == 204

    # Local download returns file bytes
    storage = LocalStorage(base_directory=str(tmp_path / "uploads"))
    storage.upload("pol/v1/test.pdf", b"%PDF-1.4 hello")
    doc = PolicyDocument(
        policy_id=policy.id,
        file_name="test.pdf",
        file_hash="1" * 64,
        mime_type="application/pdf",
        file_size=14,
        version=1,
        status="completed",
        storage_backend="local",
        storage_key="pol/v1/test.pdf",
    )
    db_session.add(doc)
    db_session.flush()

    monkeypatch.setattr("app.api.v1.endpoints.documents.get_document_storage", lambda backend=None, **kwargs: storage)
    dl_resp = client.get(f"/api/v1/documents/{doc.id}/download")
    assert dl_resp.status_code == 200
    assert dl_resp.content == b"%PDF-1.4 hello"


def test_filename_sanitization_cases():
    from app.services.policy_document_service import _sanitize_filename

    assert _sanitize_filename("../../etc/passwd.pdf") == "passwd.pdf"
    assert _sanitize_filename("C:\\Users\\test\\..\\secret\\my file.pdf") == "my_file.pdf"
    assert _sanitize_filename("folder/sub/policy@#$.pdf") == "policy___.pdf"
    assert _sanitize_filename("") == "document.pdf"
    assert _sanitize_filename(None) == "document.pdf"
    long_name = "a" * 150 + ".pdf"
    sanitized_long = _sanitize_filename(long_name)
    assert sanitized_long.endswith(".pdf")
    assert len(sanitized_long) <= 104


def test_r2_missing_credentials_raises_clear_error():
    r2 = CloudflareR2Storage(
        bucket_name=None,
        endpoint_url=None,
        access_key_id=None,
        secret_access_key=None,
    )
    with pytest.raises(ValueError, match="incomplete"):
        _ = r2.client


def test_storage_deletion_failure_and_vector_failure_consistency(db_session: Session, tmp_path: Path):
    policy = _seed_policy(db_session)
    storage = LocalStorage(base_directory=str(tmp_path / "uploads"))
    storage.upload("pol/v1/keep.pdf", b"%PDF-1.4 keep")

    doc = PolicyDocument(
        policy_id=policy.id,
        file_name="keep.pdf",
        file_hash="2" * 64,
        mime_type="application/pdf",
        file_size=13,
        version=1,
        status="completed",
        storage_backend="local",
        storage_key="pol/v1/keep.pdf",
    )
    db_session.add(doc)
    db_session.flush()

    # 1. If vector deletion fails, original PDF in storage is preserved
    failing_vs = MagicMock()
    failing_vs.delete_by_document_id.side_effect = RuntimeError("vector error")
    svc = PolicyDocumentService(db=db_session, vector_store=failing_vs, storage=storage)
    with pytest.raises(RuntimeError):
        svc.delete_document(doc.id)
    assert storage.exists("pol/v1/keep.pdf") is True

    # 2. If DB succeeds but storage.delete fails, 502 is raised (not silently ignored)
    mock_db = MagicMock()
    mock_doc = MagicMock(id=doc.id, storage_key="pol/v1/keep.pdf", storage_backend="local")
    ok_vs = MagicMock()
    failing_storage = MagicMock()
    failing_storage.backend_name = "local"
    failing_storage.delete.side_effect = RuntimeError("R2 down")
    svc2 = PolicyDocumentService(db=mock_db, vector_store=ok_vs, storage=failing_storage)
    svc2.get_document = MagicMock(return_value=mock_doc)
    svc2.repo = MagicMock()
    with pytest.raises(HTTPException) as exc_info:
        svc2.delete_document(doc.id)
    assert exc_info.value.status_code == 502


@pytest.mark.asyncio
async def test_db_commit_failure_cleans_up_uploaded_object(db_session: Session, tmp_path: Path):
    policy = _seed_policy(db_session)
    storage = LocalStorage(base_directory=str(tmp_path / "uploads"))
    vector_store = ChromaVectorStore(persist_directory=str(tmp_path / "chroma"))
    svc = PolicyDocumentService(db=db_session, vector_store=vector_store, storage=storage)

    # Simulate DB commit failure on the final commit
    original_commit = db_session.commit
    call_count = 0

    def flaky_commit():
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise RuntimeError("DB commit failed")
        return original_commit()

    db_session.commit = flaky_commit
    pdf_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()
    with pytest.raises(HTTPException):
        await svc.ingest_pdf(
            policy_id=policy.id,
            file=UploadFile(filename="motor_policy_v1.pdf", file=io.BytesIO(pdf_bytes)),
        )
    assert list((tmp_path / "uploads").rglob("*.pdf")) == []


def test_download_resolves_recorded_storage_backend(client: TestClient, db_session: Session, monkeypatch):
    policy = _seed_policy(db_session)
    doc = PolicyDocument(
        policy_id=policy.id,
        file_name="r2_doc.pdf",
        file_hash="3" * 64,
        mime_type="application/pdf",
        file_size=100,
        version=1,
        status="completed",
        storage_backend="r2",
        storage_key="pol/v1/r2_doc.pdf",
    )
    db_session.add(doc)
    db_session.flush()

    mock_r2 = MagicMock()
    mock_r2.generate_presigned_download_url.return_value = "https://r2.example.com/signed"
    monkeypatch.setattr(settings, "DOCUMENT_STORAGE_BACKEND", "local")
    monkeypatch.setattr("app.api.v1.endpoints.documents.get_document_storage", lambda backend=None, **kwargs: mock_r2 if backend == "r2" else MagicMock())

    resp = client.get(f"/api/v1/documents/{doc.id}/download")
    assert resp.status_code == 200
    assert resp.json()["download_url"] == "https://r2.example.com/signed"
