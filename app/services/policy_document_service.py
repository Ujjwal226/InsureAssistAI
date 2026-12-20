import hashlib
import logging
import re
from pathlib import Path
from typing import Optional
from uuid import UUID

logger = logging.getLogger(__name__)


def _sanitize_filename(raw_name: Optional[str]) -> str:
    if not raw_name:
        return "document.pdf"
    base = Path(raw_name.replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    if not cleaned:
        return "document.pdf"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    stem = cleaned[:-4][:100] or "document"
    return f"{stem}.pdf"

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.ai.ingestion.embeddings import EmbeddingService, get_embedding_service
from app.ai.ingestion.pdf_loader import extract_pdf_pages
from app.ai.ingestion.text_splitter import RecursiveCharacterTextSplitter
from app.ai.retrieval.vector_store import BaseVectorStore, get_vector_store
from app.models.policy_document import PolicyDocument
from app.repositories.policy_document_repository import PolicyDocumentRepository
from app.repositories.policy_repository import PolicyRepository
from app.services.storage import BaseDocumentStorage, get_document_storage

MAX_PDF_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB
ALLOWED_MIME_TYPES = {"application/pdf", "application/x-pdf"}


class PolicyDocumentService:
    def __init__(
        self,
        db: Session,
        vector_store: Optional[BaseVectorStore] = None,
        embedding_service: Optional[EmbeddingService] = None,
        storage: Optional[BaseDocumentStorage] = None,
        chunk_size: int = 800,
        chunk_overlap: int = 150,
    ) -> None:
        self.db = db
        self.repo = PolicyDocumentRepository(db)
        self.policy_repo = PolicyRepository(db)
        self.vector_store = vector_store or get_vector_store()
        self.embedding_service = embedding_service or get_embedding_service()
        self.storage = storage or get_document_storage(db=self.db)
        self.splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )

    async def ingest_pdf(
        self,
        policy_id: UUID,
        file: UploadFile,
        version: Optional[int] = None,
        user_id: Optional[UUID] = None,
    ) -> PolicyDocument:
        policy = self.policy_repo.get_by_id(policy_id, user_id=user_id)
        if policy is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Policy '{policy_id}' not found.",
            )

        file_name = file.filename or "document.pdf"
        if not file_name.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only .pdf files are supported.",
            )

        if file.content_type and file.content_type.lower() not in ALLOWED_MIME_TYPES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid MIME type '{file.content_type}'. Expected application/pdf.",
            )

        file_bytes = await file.read()
        if not file_bytes:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded PDF file is empty.",
            )

        if len(file_bytes) > MAX_PDF_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File size exceeds maximum limit of {MAX_PDF_SIZE_BYTES // (1024 * 1024)} MB.",
            )

        file_hash = hashlib.sha256(file_bytes).hexdigest()
        existing = self.repo.get_by_policy_and_hash(policy_id=policy_id, file_hash=file_hash)
        if existing is not None and version is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate document already ingested for policy '{policy_id}' (document_id={existing.id}).",
            )

        assigned_version = version if version is not None else (self.repo.get_max_version(policy_id, file_name) + 1)

        doc_record = PolicyDocument(
            policy_id=policy_id,
            file_name=file_name,
            file_hash=file_hash,
            mime_type=file.content_type or "application/pdf",
            file_size=len(file_bytes),
            version=assigned_version,
            status="processing",
        )
        doc_record = self.repo.create(doc_record)
        self.db.commit()

        safe_name = _sanitize_filename(file_name)
        storage_key = (
            str(doc_record.id)
            if self.storage.backend_name == "postgres"
            else f"{policy_id}/v{assigned_version}/{doc_record.id}_{safe_name}"
        )
        uploaded_to_storage = False
        try:
            self.storage.upload(
                key=storage_key,
                data=file_bytes,
                content_type=file.content_type or "application/pdf",
            )
            uploaded_to_storage = True

            pages = extract_pdf_pages(file_bytes)
            chunk_records: list[dict] = []
            texts_to_embed: list[str] = []

            for page in pages:
                page_chunks = self.splitter.split_text(page.text)
                for chunk_idx, chunk_text in enumerate(page_chunks):
                    chunk_id = f"{doc_record.id}_p{page.page_number}_c{chunk_idx}"
                    texts_to_embed.append(chunk_text)
                    chunk_records.append(
                        {
                            "chunk_id": chunk_id,
                            "text": chunk_text,
                            "metadata": {
                                "source_document": file_name,
                                "policy_id": str(policy_id),
                                "document_id": str(doc_record.id),
                                "page_number": page.page_number,
                                "section": page.section,
                                "version": assigned_version,
                                "chunk_id": chunk_id,
                            },
                        }
                    )

            embeddings = self.embedding_service.embed_texts(texts_to_embed)
            if len(embeddings) != len(chunk_records):
                raise ValueError("Mismatch between chunk count and generated embeddings.")

            for record, emb in zip(chunk_records, embeddings):
                record["embedding"] = emb

            self.vector_store.upsert_chunks(chunk_records)

            doc_record.status = "completed"
            doc_record.page_count = len(pages)
            doc_record.chunk_count = len(chunk_records)
            doc_record.storage_backend = self.storage.backend_name
            doc_record.storage_key = storage_key
            self.repo.update(doc_record)
            self.db.commit()
            self.db.refresh(doc_record)
            return doc_record

        except Exception as exc:
            if uploaded_to_storage:
                try:
                    self.storage.delete(storage_key)
                except Exception:
                    pass
            doc_record.status = "failed"
            doc_record.error_message = str(exc)
            self.repo.update(doc_record)
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Failed to process PDF: {exc}",
            ) from exc

    def list_documents(
        self,
        skip: int = 0,
        limit: int = 100,
        policy_id: Optional[UUID] = None,
        user_id: Optional[UUID] = None,
    ) -> list[PolicyDocument]:
        return self.repo.list_all(
            skip=skip, limit=limit, policy_id=policy_id, user_id=user_id
        )

    def get_document(
        self, document_id: UUID, user_id: Optional[UUID] = None
    ) -> PolicyDocument:
        doc = self.repo.get_by_id(document_id, user_id=user_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Document '{document_id}' not found.",
            )
        return doc

    def delete_document(
        self, document_id: UUID, user_id: Optional[UUID] = None
    ) -> None:
        doc = self.get_document(document_id, user_id=user_id)
        storage_key = doc.storage_key
        storage_backend = doc.storage_backend

        try:
            self.vector_store.delete_by_document_id(str(document_id))
            self.repo.delete(doc)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise

        if storage_key:
            storage = (
                self.storage
                if (not storage_backend or storage_backend == self.storage.backend_name)
                else get_document_storage(backend=storage_backend, db=self.db)
            )
            try:
                storage.delete(storage_key)
            except Exception as exc:
                logger.error(
                    "storage_cleanup_failed document_id=%s storage_backend=%s storage_key=%s",
                    document_id,
                    storage_backend,
                    storage_key,
                )
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail="Document metadata deleted, but stored file cleanup failed.",
                ) from exc
