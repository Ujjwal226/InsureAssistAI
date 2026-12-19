from functools import lru_cache
from typing import Any, Sequence

from app.core.config import settings


class EmbeddingService:
    """Local embedding service supporting FastEmbed (ONNX) and SentenceTransformers."""

    def __init__(
        self,
        model_name: str | None = None,
        backend: str | None = None,
    ) -> None:
        self.model_name = (model_name or settings.EMBEDDING_MODEL).strip()
        self.backend = (backend or settings.EMBEDDING_BACKEND).lower()
        self._model: Any = None

    @property
    def model(self) -> Any:
        if self._model is None:
            if self.backend == "fastembed":
                from fastembed import TextEmbedding

                self._model = TextEmbedding(model_name=self.model_name)
            else:
                from sentence_transformers import SentenceTransformer

                self._model = SentenceTransformer(self.model_name)
        return self._model

    @property
    def dimension(self) -> int:
        if self.backend == "fastembed":
            return 384
        return self.model.get_sentence_embedding_dimension() or 384

    def embed_texts(self, texts: Sequence[str], batch_size: int = 32) -> list[list[float]]:
        cleaned = [t.strip() for t in texts if t and t.strip()]
        if not cleaned:
            return []
        if self.backend == "fastembed":
            return [vec.tolist() for vec in self.model.embed(cleaned, batch_size=batch_size)]
        embeddings = self.model.encode(
            cleaned,
            batch_size=batch_size,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        return [emb.tolist() for emb in embeddings]

    def embed_query(self, query: str) -> list[float]:
        if not query or not query.strip():
            raise ValueError("Query text cannot be empty.")
        if self.backend == "fastembed":
            return next(self.model.embed([query.strip()])).tolist()
        embedding = self.model.encode(
            [query.strip()],
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        return embedding[0].tolist()


@lru_cache(maxsize=1)
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService()
