from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.ai.retrieval.vector_store import PgVectorStore
from app.core.config import settings
from app.core.database import engine
from app.models.policy_chunk import PolicyChunk
from app.models.policy_chunk_v2 import PolicyChunkV2
from app.models.policy_document import PolicyDocument
from app.schemas.customer import CustomerCreate
from app.schemas.policy import PolicyCreate
from app.services.customer_service import CustomerService
from app.services.policy_service import PolicyService
from app.services.storage import PostgresDocumentStorage
from scripts.reindex_pgvector_fastembed import reindex_documents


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


def test_policy_chunk_v2_schema_and_version_switching(monkeypatch):
    assert PolicyChunkV2.__tablename__ == "policy_chunks_v2"
    assert PolicyChunkV2.embedding.type.dim == 384

    monkeypatch.setattr(settings, "ACTIVE_EMBEDDING_TABLE", "policy_chunks")
    assert PgVectorStore()._model is PolicyChunk

    monkeypatch.setattr(settings, "ACTIVE_EMBEDDING_TABLE", "policy_chunks_v2")
    assert PgVectorStore()._model is PolicyChunkV2

    # Rollback to policy_chunks
    monkeypatch.setattr(settings, "ACTIVE_EMBEDDING_TABLE", "policy_chunks")
    assert PgVectorStore()._model is PolicyChunk


def test_reindex_dry_run_idempotency_and_failure_isolation(db_session: Session):
    cust = CustomerService(db_session).create_customer(
        CustomerCreate(full_name="Reindex User", email=f"reidx_{uuid4().hex[:8]}@example.com")
    )
    today = date.today()
    policy = PolicyService(db_session).create_policy(
        PolicyCreate(
            customer_id=cust.id,
            policy_number=f"POL-REIDX-{uuid4().hex[:8]}",
            policy_type="motor",
            status="active",
            coverage_amount=Decimal("50000.00"),
            deductible=Decimal("500.00"),
            premium=Decimal("1200.00"),
            start_date=today,
            end_date=today + timedelta(days=365),
        )
    )

    doc1_id = uuid4()
    doc2_id = uuid4()
    pdf_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()

    db_session.add(
        PolicyDocument(
            id=doc1_id,
            policy_id=policy.id,
            file_name="motor_policy_v1.pdf",
            file_hash="a" * 64,
            mime_type="application/pdf",
            file_size=len(pdf_bytes),
            version=1,
            status="completed",
            storage_backend="postgres",
            storage_key=str(doc1_id),
        )
    )
    db_session.add(
        PolicyDocument(
            id=doc2_id,
            policy_id=policy.id,
            file_name="missing_blob.pdf",
            file_hash="b" * 64,
            mime_type="application/pdf",
            file_size=100,
            version=1,
            status="completed",
            storage_backend="postgres",
            storage_key=str(doc2_id),
        )
    )
    db_session.flush()

    storage = PostgresDocumentStorage(db=db_session)
    storage.upload(str(doc1_id), pdf_bytes, "application/pdf")

    mock_vs = MagicMock()
    mock_vs.upsert_chunks.side_effect = lambda chunks: len(chunks)

    # 1. Dry-run: doc1 counted, doc2 fails gracefully, 0 upserts
    dry_stats = reindex_documents(db=db_session, vector_store=mock_vs, storage=storage, dry_run=True)
    assert dry_stats["processed"] >= 1
    assert dry_stats["failed"] >= 1
    mock_vs.upsert_chunks.assert_not_called()

    # 2. Actual run + idempotency
    stats1 = reindex_documents(db=db_session, vector_store=mock_vs, storage=storage, dry_run=False)
    stats2 = reindex_documents(db=db_session, vector_store=mock_vs, storage=storage, dry_run=False)
    assert stats1["processed"] == stats2["processed"]
    assert stats1["chunks_upserted"] == stats2["chunks_upserted"]
