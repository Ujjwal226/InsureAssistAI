from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.ai.ingestion.embeddings import EmbeddingService
from app.ai.ingestion.pdf_loader import extract_pdf_pages
from app.ai.ingestion.text_splitter import RecursiveCharacterTextSplitter
from app.ai.retrieval.hybrid_retriever import HybridRetriever
from app.ai.retrieval.vector_store import ChromaVectorStore
from app.core.config import settings
from app.core.database import engine, get_db
from app.main import app
from app.schemas.policy_document import PolicyQueryRequest
from app.services.policy_document_service import PolicyDocumentService
from app.services.rag_service import NO_EVIDENCE_MESSAGE, RAGService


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


@pytest.fixture()
def temp_vector_store(tmp_path: Path) -> ChromaVectorStore:
    return ChromaVectorStore(persist_directory=str(tmp_path / "chroma"))


def _create_customer_and_policy(client: TestClient, policy_type: str = "motor") -> tuple[str, str]:
    cust = client.post(
        "/api/v1/customers",
        json={
            "full_name": "RAG Test User",
            "email": f"rag_{uuid4().hex[:8]}@example.com",
        },
    ).json()
    today = date.today()
    pol = client.post(
        "/api/v1/policies",
        json={
            "customer_id": cust["id"],
            "policy_number": f"POL-RAG-{uuid4().hex[:8]}",
            "policy_type": policy_type,
            "status": "active",
            "coverage_amount": "50000.00",
            "deductible": "500.00",
            "premium": "1200.00",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=365)).isoformat(),
        },
    ).json()
    return cust["id"], pol["id"]


def test_pdf_text_extraction_and_page_metadata():
    pdf_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()
    pages = extract_pdf_pages(pdf_bytes)
    assert len(pages) == 3
    assert pages[0].page_number == 1
    assert "Collision Coverage" in pages[0].text
    assert pages[1].page_number == 2
    assert "Deductible" in pages[1].text


def test_recursive_text_splitter():
    splitter = RecursiveCharacterTextSplitter(chunk_size=100, chunk_overlap=20)
    text = "Paragraph one.\n\n" + ("Sentence two. " * 15)
    chunks = splitter.split_text(text)
    assert len(chunks) >= 2


def test_embedding_generation():
    emb_service = EmbeddingService()
    vectors = emb_service.embed_texts(["Collision coverage up to $50,000.", "Annual deductible is $1,000."])
    assert len(vectors) == 2
    assert len(vectors[0]) == 384
    assert len(vectors[1]) == 384


def test_invalid_file_rejection(client: TestClient):
    _, policy_id = _create_customer_and_policy(client)
    resp = client.post(
        "/api/v1/documents/upload",
        data={"policy_id": policy_id},
        files={"file": ("notes.txt", b"not a pdf", "text/plain")},
    )
    assert resp.status_code == 400


def test_pdf_upload_and_duplicate_detection(client: TestClient, temp_vector_store: ChromaVectorStore, monkeypatch):
    monkeypatch.setattr("app.services.policy_document_service.get_vector_store", lambda: temp_vector_store)
    _, policy_id = _create_customer_and_policy(client)
    pdf_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()

    resp1 = client.post(
        "/api/v1/documents/upload",
        data={"policy_id": policy_id},
        files={"file": ("motor_policy_v1.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp1.status_code == 201, resp1.text
    doc = resp1.json()
    assert doc["status"] == "completed"
    assert doc["page_count"] == 3
    assert doc["chunk_count"] >= 3

    # Duplicate upload for same policy should return 409
    resp2 = client.post(
        "/api/v1/documents/upload",
        data={"policy_id": policy_id},
        files={"file": ("motor_policy_v1.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp2.status_code == 409


@pytest.mark.asyncio
async def test_retrieval_filtering_version_isolation_and_rag(
    db_session: Session,
    client: TestClient,
    temp_vector_store: ChromaVectorStore,
):
    _, motor_policy_id = _create_customer_and_policy(client, policy_type="motor")
    _, health_policy_id = _create_customer_and_policy(client, policy_type="health")

    service = PolicyDocumentService(db=db_session, vector_store=temp_vector_store)

    from fastapi import UploadFile
    import io

    motor_v1_bytes = Path("data/policies/motor_policy_v1.pdf").read_bytes()
    motor_v2_bytes = Path("data/policies/motor_policy_v2.pdf").read_bytes()
    health_v1_bytes = Path("data/policies/health_policy_v1.pdf").read_bytes()

    await service.ingest_pdf(
        policy_id=motor_policy_id,
        file=UploadFile(filename="motor_policy.pdf", file=io.BytesIO(motor_v1_bytes)),
        version=1,
    )
    await service.ingest_pdf(
        policy_id=motor_policy_id,
        file=UploadFile(filename="motor_policy.pdf", file=io.BytesIO(motor_v2_bytes)),
        version=2,
    )
    await service.ingest_pdf(
        policy_id=health_policy_id,
        file=UploadFile(filename="health_policy.pdf", file=io.BytesIO(health_v1_bytes)),
        version=1,
    )

    retriever = HybridRetriever(vector_store=temp_vector_store)

    # Semantic search with policy_id filter
    sem_results = retriever.semantic_search("windshield chip repair", top_k=3, policy_id=str(motor_policy_id))
    assert len(sem_results) >= 1
    assert all(r["metadata"]["policy_id"] == str(motor_policy_id) for r in sem_results)

    # BM25 search with version isolation (version=2 has windshield chip repair)
    bm25_v2 = retriever.bm25_search("windshield chip repair", top_k=3, policy_id=str(motor_policy_id), version=2)
    assert len(bm25_v2) >= 1
    assert all(r["metadata"]["version"] == 2 for r in bm25_v2)

    # Hybrid retrieval
    hybrid = retriever.retrieve("standard deductible", top_k=3, policy_id=str(motor_policy_id))
    assert len(hybrid) >= 1
    assert "rrf_score" in hybrid[0]

    # RAG with mocked Groq LLM
    mock_groq = MagicMock()
    mock_groq.chat.completions.create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="The standard deductible is $500."))]
    )
    rag = RAGService(retriever=retriever, groq_client=mock_groq)

    rag_resp = rag.answer_policy_question(
        PolicyQueryRequest(question="What is the standard deductible?", policy_id=motor_policy_id, top_k=3)
    )
    assert "500" in rag_resp.answer
    assert len(rag_resp.citations) >= 1
    assert rag_resp.citations[0].policy_id == str(motor_policy_id)
    assert rag_resp.citations[0].page_number >= 1

    # No-evidence question (nonexistent policy_id)
    no_ev_resp = rag.answer_policy_question(
        PolicyQueryRequest(question="What is covered?", policy_id=uuid4(), top_k=3)
    )
    assert no_ev_resp.answer == NO_EVIDENCE_MESSAGE
    assert no_ev_resp.citations == []
