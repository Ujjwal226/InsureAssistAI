from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.claim_document import ClaimDocument


class DocumentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(self, document: ClaimDocument) -> ClaimDocument:
        self.db.add(document)
        self.db.flush()
        self.db.refresh(document)
        return document

    def get_by_id(self, document_id: UUID) -> Optional[ClaimDocument]:
        stmt = select(ClaimDocument).where(ClaimDocument.id == document_id)
        return self.db.scalar(stmt)

    def list_by_claim_id(self, claim_id: UUID) -> list[ClaimDocument]:
        stmt = (
            select(ClaimDocument)
            .where(ClaimDocument.claim_id == claim_id)
            .order_by(ClaimDocument.uploaded_at.asc())
        )
        return list(self.db.scalars(stmt).all())
