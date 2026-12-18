from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.ai.ingestion.embeddings import EmbeddingService
from app.ai.retrieval.hybrid_retriever import HybridRetriever
from app.ai.retrieval.vector_store import PgVectorStore
from app.core.config import settings
from app.models.policy_chunk import PolicyChunk
from app.schemas.policy_document import PolicyQueryRequest
from app.services.rag_service import RAGService


def _pgvector_available() -> bool:
    try:
        eng = create_engine(settings.DATABASE_URL)
        with eng.connect() as conn:
            res = conn.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            ).scalar()
        eng.dispose()
        return res == 1
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _pgvector_available(),
    reason="PostgreSQL 'vector' extension is not installed on the current DATABASE_URL.",
)


@pytest.fixture()
def pg_session_factory():
    eng = create_engine(settings.DATABASE_URL, pool_pre_ping=True)
    factory = sessionmaker(bind=eng, autoflush=False, autocommit=False)
    yield factory
    eng.dispose()


def test_live_pgvector_crud_filtering_persistence_and_rag(pg_session_factory):
    store = PgVectorStore(session_factory=pg_session_factory)
    emb_service = EmbeddingService()

    pol_1 = f"test-pol-{uuid4().hex[:8]}"
    pol_2 = f"test-pol-{uuid4().hex[:8]}"
    doc_1 = f"test-doc-{uuid4().hex[:8]}"
    doc_2 = f"test-doc-{uuid4().hex[:8]}"

    texts = [
        "Collision coverage pays up to $50,000 with a $500 deductible.",
        "Emergency room visits are covered 24/7 under health policy.",
    ]
    vectors = emb_service.embed_texts(texts)

    chunks = [
        {
            "chunk_id": f"{doc_1}_p1_c0",
            "text": texts[0],
            "embedding": vectors[0],
            "metadata": {
                "source_document": "motor_test.pdf",
                "policy_id": pol_1,
                "document_id": doc_1,
                "page_number": 1,
                "section": "Section 1: Coverage",
                "version": 1,
                "chunk_id": f"{doc_1}_p1_c0",
            },
        },
        {
            "chunk_id": f"{doc_2}_p2_c0",
            "text": texts[1],
            "embedding": vectors[1],
            "metadata": {
                "source_document": "health_test.pdf",
                "policy_id": pol_2,
                "document_id": doc_2,
                "page_number": 2,
                "section": "Section 2: Emergency",
                "version": 1,
                "chunk_id": f"{doc_2}_p2_c0",
            },
        },
    ]

    try:
        # 1. Insert & Upsert (duplicate chunk_id updates instead of failing)
        assert store.upsert_chunks(chunks) == 2
        assert store.upsert_chunks(chunks) == 2

        # 2. Cosine similarity search + policy filtering + metadata preservation
        q_vec = emb_service.embed_query("What is the collision deductible?")
        res = store.query(q_vec, top_k=5, policy_id=pol_1, version=1)
        assert len(res) == 1
        assert res[0]["metadata"]["policy_id"] == pol_1
        assert res[0]["metadata"]["page_number"] == 1
        assert res[0]["metadata"]["source_document"] == "motor_test.pdf"
        assert res[0]["score"] > 0.3

        # 3. Empty results for unrelated policy
        assert store.query(q_vec, top_k=5, policy_id="nonexistent-policy") == []

        # 4. Persistence across a brand new PgVectorStore / session factory (simulating restart)
        new_store = PgVectorStore(session_factory=pg_session_factory)
        persisted = new_store.get_chunks_by_filter(policy_id=pol_1, version=1)
        assert len(persisted) == 1
        assert persisted[0]["chunk_id"] == f"{doc_1}_p1_c0"

        # 5. End-to-end HybridRetriever + RAGService (mocked Groq)
        retriever = HybridRetriever(vector_store=new_store, embedding_service=emb_service)
        mock_groq = MagicMock()
        mock_groq.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="The deductible is $500."))]
        )
        rag = RAGService(retriever=retriever, groq_client=mock_groq)
        rag_resp = rag.answer_policy_question(
            PolicyQueryRequest(question="What is the deductible?", policy_id=None, top_k=3)
        )
        assert "500" in rag_resp.answer
        assert len(rag_resp.citations) >= 1

        # 6. Transaction rollback test
        session = pg_session_factory()
        try:
            session.add(
                PolicyChunk(
                    chunk_id=f"{doc_1}_rollback_test",
                    policy_id=pol_1,
                    document_id=doc_1,
                    source_document="rollback.pdf",
                    page_number=1,
                    section="Test",
                    version=1,
                    text="Should be rolled back",
                    embedding=vectors[0],
                )
            )
            session.rollback()
        finally:
            session.close()
        assert len(new_store.get_chunks_by_filter(policy_id=pol_1)) == 1

    finally:
        # 7. Cleanup test records
        store.delete_by_document_id(doc_1)
        store.delete_by_document_id(doc_2)
        assert store.get_chunks_by_filter(policy_id=pol_1) == []
        assert store.get_chunks_by_filter(policy_id=pol_2) == []
