from types import SimpleNamespace
from unittest.mock import MagicMock

from app.ai.retrieval.vector_store import ChromaVectorStore, PgVectorStore, get_vector_store
from app.core.config import settings
from app.models.policy_chunk import PolicyChunk


def test_vector_backend_factory_selection(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "VECTOR_BACKEND", "pgvector")
    assert isinstance(get_vector_store(), PgVectorStore)

    monkeypatch.setattr(settings, "VECTOR_BACKEND", "chroma")
    monkeypatch.setattr(settings, "CHROMA_DIRECTORY", str(tmp_path / "chroma"))
    assert isinstance(get_vector_store(), ChromaVectorStore)


def test_policy_chunk_model_schema():
    assert PolicyChunk.__tablename__ == "policy_chunks"
    assert PolicyChunk.embedding.type.dim == 384


def test_pgvector_store_upsert_query_filter_delete_with_mock_session():
    mock_session = MagicMock()
    mock_factory = MagicMock(return_value=mock_session)
    store = PgVectorStore(session_factory=mock_factory)

    # 1. Upsert empty
    assert store.upsert_chunks([]) == 0
    mock_session.execute.assert_not_called()

    # 2. Upsert chunks
    chunks = [
        {
            "chunk_id": "doc1_p1_c0",
            "text": "Collision coverage up to $50,000.",
            "embedding": [0.1] * 384,
            "metadata": {
                "source_document": "motor.pdf",
                "policy_id": "pol-1",
                "document_id": "doc-1",
                "page_number": 1,
                "section": "Coverage",
                "version": 1,
                "chunk_id": "doc1_p1_c0",
            },
        }
    ]
    assert store.upsert_chunks(chunks) == 1
    mock_session.execute.assert_called_once()
    mock_session.commit.assert_called_once()

    # 3. Query mapping
    fake_chunk = SimpleNamespace(
        chunk_id="doc1_p1_c0",
        text="Collision coverage up to $50,000.",
        source_document="motor.pdf",
        policy_id="pol-1",
        document_id="doc-1",
        page_number=1,
        section="Coverage",
        version=1,
    )
    mock_session.execute.return_value.all.return_value = [(fake_chunk, 0.15)]
    results = store.query([0.1] * 384, top_k=5, policy_id="pol-1", version=1)
    assert len(results) == 1
    assert results[0]["score"] == 0.85
    assert results[0]["metadata"]["policy_id"] == "pol-1"
    assert results[0]["metadata"]["page_number"] == 1

    # 4. Empty query
    mock_session.execute.return_value.all.return_value = []
    assert store.query([0.1] * 384, top_k=5, policy_id="nonexistent") == []

    # 5. Get chunks by filter (for BM25)
    mock_session.scalars.return_value.all.return_value = [fake_chunk]
    filtered = store.get_chunks_by_filter(policy_id="pol-1", version=1)
    assert len(filtered) == 1
    assert filtered[0]["chunk_id"] == "doc1_p1_c0"

    # 6. Delete by document_id
    store.delete_by_document_id("doc-1")
    assert mock_session.commit.call_count == 2
