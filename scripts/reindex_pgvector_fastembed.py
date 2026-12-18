import argparse
import logging
import sys
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.ingestion.embeddings import EmbeddingService
from app.ai.ingestion.pdf_loader import extract_pdf_pages
from app.ai.ingestion.text_splitter import RecursiveCharacterTextSplitter
from app.ai.retrieval.vector_store import PgVectorStore
from app.core.database import SessionLocal
from app.models.policy_chunk_v2 import PolicyChunkV2
from app.models.policy_document import PolicyDocument
from app.services.storage import PostgresDocumentStorage

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("reindex_fastembed")


def reindex_documents(
    db: Session,
    vector_store: Optional[PgVectorStore] = None,
    embedding_service: Optional[EmbeddingService] = None,
    storage: Optional[PostgresDocumentStorage] = None,
    dry_run: bool = False,
    chunk_size: int = 800,
    chunk_overlap: int = 150,
) -> dict[str, Any]:
    """
    Re-index completed PolicyDocument records from policy_document_blobs into
    policy_chunks_v2 using FastEmbed without modifying policy_chunks.
    """
    active_vs = vector_store or PgVectorStore(table_model=PolicyChunkV2)
    active_emb = embedding_service or EmbeddingService(backend="fastembed")
    active_storage = storage or PostgresDocumentStorage(db=db)
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    docs = list(
        db.scalars(
            select(PolicyDocument)
            .where(PolicyDocument.status == "completed")
            .order_by(PolicyDocument.created_at.asc())
        ).all()
    )

    stats = {
        "total_eligible": len(docs),
        "processed": 0,
        "skipped": 0,
        "failed": 0,
        "chunks_upserted": 0,
        "dry_run": dry_run,
    }

    for doc in docs:
        if not doc.storage_key or doc.storage_backend != "postgres":
            logger.info("Skipping document_id=%s (storage_backend=%s)", doc.id, doc.storage_backend)
            stats["skipped"] += 1
            continue

        try:
            pdf_bytes = active_storage.download(doc.storage_key)
            pages = extract_pdf_pages(pdf_bytes)

            chunk_records: list[dict[str, Any]] = []
            texts: list[str] = []
            for page in pages:
                for chunk_idx, chunk_text in enumerate(splitter.split_text(page.text)):
                    chunk_id = f"{doc.id}_p{page.page_number}_c{chunk_idx}"
                    texts.append(chunk_text)
                    chunk_records.append(
                        {
                            "chunk_id": chunk_id,
                            "text": chunk_text,
                            "metadata": {
                                "source_document": doc.file_name,
                                "policy_id": str(doc.policy_id),
                                "document_id": str(doc.id),
                                "page_number": page.page_number,
                                "section": page.section,
                                "version": doc.version,
                                "chunk_id": chunk_id,
                                "embedding_model": "Qdrant/all-MiniLM-L6-v2-onnx",
                                "embedding_backend": "fastembed",
                                "embedding_version": 2,
                            },
                        }
                    )

            if dry_run:
                logger.info("[DRY-RUN] document_id=%s -> %d chunks", doc.id, len(chunk_records))
                stats["processed"] += 1
                stats["chunks_upserted"] += len(chunk_records)
                continue

            embeddings = active_emb.embed_texts(texts)
            if len(embeddings) != len(chunk_records):
                raise ValueError("Mismatch between chunk count and embedding count.")
            for rec, emb in zip(chunk_records, embeddings):
                rec["embedding"] = emb

            upserted = active_vs.upsert_chunks(chunk_records)
            stats["processed"] += 1
            stats["chunks_upserted"] += upserted
            logger.info("Re-indexed document_id=%s -> %d chunks", doc.id, upserted)

        except Exception as exc:
            stats["failed"] += 1
            logger.error("Failed document_id=%s: %s", doc.id, exc)

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description="Re-index policy PDFs into policy_chunks_v2 using FastEmbed.")
    parser.add_argument("--dry-run", action="store_true", help="Count chunks without writing to policy_chunks_v2.")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        result = reindex_documents(db=db, dry_run=args.dry_run)
        print(f"Re-indexing summary: {result}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
