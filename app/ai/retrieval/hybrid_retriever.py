import re
from typing import Any, Optional

from rank_bm25 import BM25Okapi

from app.ai.ingestion.embeddings import EmbeddingService, get_embedding_service
from app.ai.retrieval.vector_store import BaseVectorStore, get_vector_store


def _tokenize(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


class HybridRetriever:
    """Combines semantic vector search and BM25 keyword search using Reciprocal Rank Fusion."""

    def __init__(
        self,
        vector_store: Optional[BaseVectorStore] = None,
        embedding_service: Optional[EmbeddingService] = None,
        rrf_k: int = 60,
    ) -> None:
        self.vector_store = vector_store or get_vector_store()
        self.embedding_service = embedding_service or get_embedding_service()
        self.rrf_k = rrf_k

    def semantic_search(
        self,
        query: str,
        top_k: int = 5,
        policy_id: Optional[str] = None,
        version: Optional[int] = None,
        policy_ids: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        if policy_ids is not None and len(policy_ids) == 0:
            return []
        query_embedding = self.embedding_service.embed_query(query)
        return self.vector_store.query(
            query_embedding=query_embedding,
            top_k=top_k,
            policy_id=policy_id,
            version=version,
            policy_ids=policy_ids,
        )

    def bm25_search(
        self,
        query: str,
        top_k: int = 5,
        policy_id: Optional[str] = None,
        version: Optional[int] = None,
        policy_ids: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        if policy_ids is not None and len(policy_ids) == 0:
            return []
        corpus_chunks = self.vector_store.get_chunks_by_filter(
            policy_id=policy_id,
            version=version,
        )
        if policy_ids is not None:
            allowed = {str(pid) for pid in policy_ids}
            corpus_chunks = [
                c for c in corpus_chunks if str(c["metadata"].get("policy_id", "")) in allowed
            ]
        if not corpus_chunks:
            return []

        tokenized_corpus = [_tokenize(c["text"]) for c in corpus_chunks]
        bm25 = BM25Okapi(tokenized_corpus)
        query_tokens = _tokenize(query)
        if not query_tokens:
            return []

        scores = bm25.get_scores(query_tokens)
        query_set = set(query_tokens)
        scored = [
            {
                "chunk_id": chunk["chunk_id"],
                "text": chunk["text"],
                "metadata": chunk["metadata"],
                "score": float(score),
            }
            for chunk, doc_tokens, score in zip(corpus_chunks, tokenized_corpus, scores)
            if score > 0 or (query_set & set(doc_tokens))
        ]
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    def retrieve(
        self,
        query: str,
        top_k: int = 5,
        policy_id: Optional[str] = None,
        version: Optional[int] = None,
        relevance_threshold: float = 0.0,
        policy_ids: Optional[list[str]] = None,
    ) -> list[dict[str, Any]]:
        if policy_ids is not None and len(policy_ids) == 0:
            return []

        fetch_k = max(top_k * 2, 10)
        semantic_results = self.semantic_search(
            query=query,
            top_k=fetch_k,
            policy_id=policy_id,
            version=version,
            policy_ids=policy_ids,
        )
        bm25_results = self.bm25_search(
            query=query,
            top_k=fetch_k,
            policy_id=policy_id,
            version=version,
            policy_ids=policy_ids,
        )

        rrf_scores: dict[str, float] = {}
        chunk_map: dict[str, dict[str, Any]] = {}

        for rank, item in enumerate(semantic_results, start=1):
            cid = item["chunk_id"]
            chunk_map[cid] = item
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (self.rrf_k + rank)

        for rank, item in enumerate(bm25_results, start=1):
            cid = item["chunk_id"]
            if cid not in chunk_map:
                chunk_map[cid] = item
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (self.rrf_k + rank)

        fused: list[dict[str, Any]] = []
        for cid, rrf_score in rrf_scores.items():
            entry = dict(chunk_map[cid])
            entry["rrf_score"] = rrf_score
            if rrf_score >= relevance_threshold:
                fused.append(entry)

        fused.sort(key=lambda x: x["rrf_score"], reverse=True)
        return fused[:top_k]
