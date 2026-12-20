from abc import ABC, abstractmethod
from typing import Any, Optional

import chromadb
from chromadb.config import Settings as ChromaSettings

from app.core.config import settings


class BaseVectorStore(ABC):
    """Common vector storage interface for local ChromaDB and cloud pgvector."""

    @abstractmethod
    def upsert_chunks(self, chunks: list[dict[str, Any]]) -> int:
        """Store or update chunk text, embeddings, and metadata."""

    @abstractmethod
    def query(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        policy_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        """Query similar chunks with optional policy_id and version filters."""

    @abstractmethod
    def delete_by_document_id(self, document_id: str) -> None:
        """Delete all chunks belonging to a specific document_id."""

    @abstractmethod
    def get_chunks_by_filter(
        self,
        policy_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        """Fetch stored chunks for BM25 keyword search or index rebuilding."""


class ChromaVectorStore(BaseVectorStore):
    """Local ChromaDB vector store implementation."""

    COLLECTION_NAME = "policy_chunks"

    def __init__(self, persist_directory: Optional[str] = None) -> None:
        self.persist_directory = persist_directory or settings.CHROMA_DIRECTORY
        self._client = chromadb.PersistentClient(
            path=self.persist_directory,
            settings=ChromaSettings(anonymized_telemetry=False),
        )
        self._collection = self._client.get_or_create_collection(
            name=self.COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )

    @staticmethod
    def _build_where(
        policy_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> Optional[dict[str, Any]]:
        conditions: list[dict[str, Any]] = []
        if policy_id is not None:
            conditions.append({"policy_id": str(policy_id)})
        if version is not None:
            conditions.append({"version": int(version)})
        if not conditions:
            return None
        if len(conditions) == 1:
            return conditions[0]
        return {"$and": conditions}

    def upsert_chunks(self, chunks: list[dict[str, Any]]) -> int:
        if not chunks:
            return 0
        ids = [str(c["chunk_id"]) for c in chunks]
        documents = [c["text"] for c in chunks]
        embeddings = [c["embedding"] for c in chunks]
        metadatas = [c["metadata"] for c in chunks]

        self._collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        return len(chunks)

    def query(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        policy_id: Optional[str] = None,
        version: Optional[int] = None,
        policy_ids: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        if policy_ids is not None and len(policy_ids) == 0:
            return []
        where = self._build_where(policy_id=policy_id, version=version)
        if policy_id is None and policy_ids is not None:
            in_filter = {"policy_id": {"$in": [str(pid) for pid in policy_ids]}}
            if where is None:
                where = in_filter
            else:
                where = {"$and": [where, in_filter]}
        count = self._collection.count()
        if count == 0:
            return []

        n_results = min(top_k, count)
        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        dists = results.get("distances", [[]])[0]
        ids = results.get("ids", [[]])[0]

        output: list[dict[str, Any]] = []
        for chunk_id, doc, meta, dist in zip(ids, docs, metas, dists):
            similarity = max(0.0, 1.0 - float(dist))
            output.append(
                {
                    "chunk_id": chunk_id,
                    "text": doc,
                    "metadata": meta,
                    "score": similarity,
                }
            )
        return output

    def delete_by_document_id(self, document_id: str) -> None:
        self._collection.delete(where={"document_id": str(document_id)})

    def get_chunks_by_filter(
        self,
        policy_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        where = self._build_where(policy_id=policy_id, version=version)
        results = self._collection.get(
            where=where,
            include=["documents", "metadatas"],
        )
        ids = results.get("ids", [])
        docs = results.get("documents", [])
        metas = results.get("metadatas", [])

        return [
            {
                "chunk_id": cid,
                "text": doc,
                "metadata": meta,
            }
            for cid, doc, meta in zip(ids, docs, metas)
        ]


class PgVectorStore(BaseVectorStore):
    """Cloud PostgreSQL + pgvector store implementation (interface-compatible)."""

    def __init__(self, session_factory=None, table_model=None) -> None:
        from app.core.database import SessionLocal
        from app.models.policy_chunk import PolicyChunk
        from app.models.policy_chunk_v2 import PolicyChunkV2

        self._session_factory = session_factory or SessionLocal
        if table_model is not None:
            self._model = table_model
        elif settings.ACTIVE_EMBEDDING_TABLE == "policy_chunks_v2":
            self._model = PolicyChunkV2
        else:
            self._model = PolicyChunk

    def upsert_chunks(self, chunks: list[dict[str, Any]]) -> int:
        if not chunks:
            return 0
        from sqlalchemy.dialects.postgresql import insert
        from app.models.policy_chunk_v2 import PolicyChunkV2

        Model = self._model
        is_v2 = Model is PolicyChunkV2

        rows = []
        for c in chunks:
            meta = c["metadata"]
            row = {
                "chunk_id": str(c["chunk_id"]),
                "policy_id": str(meta["policy_id"]),
                "document_id": str(meta["document_id"]),
                "source_document": str(meta["source_document"]),
                "page_number": int(meta["page_number"]),
                "section": str(meta.get("section", "General")),
                "version": int(meta.get("version", 1)),
                "text": c["text"],
                "embedding": c["embedding"],
            }
            if is_v2:
                row["embedding_model"] = str(meta.get("embedding_model", "Qdrant/all-MiniLM-L6-v2-onnx"))
                row["embedding_backend"] = str(meta.get("embedding_backend", "fastembed"))
                row["embedding_version"] = int(meta.get("embedding_version", 2))
            rows.append(row)

        session = self._session_factory()
        try:
            stmt = insert(Model).values(rows)
            stmt = stmt.on_conflict_do_update(
                index_elements=[Model.chunk_id],
                set_={
                    "text": stmt.excluded.text,
                    "embedding": stmt.excluded.embedding,
                    "section": stmt.excluded.section,
                    "page_number": stmt.excluded.page_number,
                    "version": stmt.excluded.version,
                },
            )
            session.execute(stmt)
            session.commit()
            return len(rows)
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def query(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        policy_id: Optional[str] = None,
        version: Optional[int] = None,
        policy_ids: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        from sqlalchemy import select

        if policy_ids is not None and len(policy_ids) == 0:
            return []

        Model = self._model
        session = self._session_factory()
        try:
            distance_expr = Model.embedding.cosine_distance(query_embedding).label("distance")
            stmt = select(Model, distance_expr)
            if policy_id is not None:
                stmt = stmt.where(Model.policy_id == str(policy_id))
            elif policy_ids is not None:
                stmt = stmt.where(Model.policy_id.in_([str(pid) for pid in policy_ids]))
            if version is not None:
                stmt = stmt.where(Model.version == int(version))
            stmt = stmt.order_by(distance_expr).limit(top_k)

            rows = session.execute(stmt).all()
            output: list[dict[str, Any]] = []
            for chunk, dist in rows:
                similarity = max(0.0, 1.0 - float(dist))
                output.append(
                    {
                        "chunk_id": chunk.chunk_id,
                        "text": chunk.text,
                        "metadata": {
                            "source_document": chunk.source_document,
                            "policy_id": chunk.policy_id,
                            "document_id": chunk.document_id,
                            "page_number": chunk.page_number,
                            "section": chunk.section,
                            "version": chunk.version,
                            "chunk_id": chunk.chunk_id,
                        },
                        "score": similarity,
                    }
                )
            return output
        finally:
            session.close()

    def delete_by_document_id(self, document_id: str) -> None:
        from sqlalchemy import delete

        Model = self._model
        session = self._session_factory()
        try:
            stmt = delete(Model).where(Model.document_id == str(document_id))
            session.execute(stmt)
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def get_chunks_by_filter(
        self,
        policy_id: Optional[str] = None,
        version: Optional[int] = None,
    ) -> list[dict[str, Any]]:
        from sqlalchemy import select

        Model = self._model
        session = self._session_factory()
        try:
            stmt = select(Model)
            if policy_id is not None:
                stmt = stmt.where(Model.policy_id == str(policy_id))
            if version is not None:
                stmt = stmt.where(Model.version == int(version))
            chunks = session.scalars(stmt).all()
            return [
                {
                    "chunk_id": chunk.chunk_id,
                    "text": chunk.text,
                    "metadata": {
                        "source_document": chunk.source_document,
                        "policy_id": chunk.policy_id,
                        "document_id": chunk.document_id,
                        "page_number": chunk.page_number,
                        "section": chunk.section,
                        "version": chunk.version,
                        "chunk_id": chunk.chunk_id,
                    },
                }
                for chunk in chunks
            ]
        finally:
            session.close()


def get_vector_store() -> BaseVectorStore:
    backend = settings.VECTOR_BACKEND.lower()
    if backend == "pgvector":
        return PgVectorStore()
    return ChromaVectorStore()
