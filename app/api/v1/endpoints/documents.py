from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.models.user import User
from app.schemas.policy_document import PolicyDocumentResponse, PolicyDocumentStatusResponse
from app.services.policy_document_service import PolicyDocumentService
from app.services.storage import get_document_storage

router = APIRouter(prefix="/documents", tags=["Policy Documents"])


@router.post("/upload", response_model=PolicyDocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_policy_document(
    policy_id: UUID = Form(...),
    version: Optional[int] = Form(default=None, ge=1),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await PolicyDocumentService(db).ingest_pdf(
        policy_id=policy_id,
        file=file,
        version=version,
        user_id=current_user.id,
    )


@router.get("", response_model=list[PolicyDocumentResponse])
def list_policy_documents(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    policy_id: Optional[UUID] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return PolicyDocumentService(db).list_documents(
        skip=skip,
        limit=limit,
        policy_id=policy_id,
        user_id=current_user.id,
    )


@router.get("/{id}", response_model=PolicyDocumentResponse)
def get_policy_document(
    id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return PolicyDocumentService(db).get_document(id, user_id=current_user.id)


@router.get("/{id}/status", response_model=PolicyDocumentStatusResponse)
def get_policy_document_status(
    id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return PolicyDocumentService(db).get_document(id, user_id=current_user.id)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_policy_document(
    id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    PolicyDocumentService(db).delete_document(id, user_id=current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{document_id}/download")
def download_policy_document(
    document_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = PolicyDocumentService(db).get_document(document_id, user_id=current_user.id)
    if not doc.storage_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Original PDF file is not available for this legacy document.",
        )

    storage = get_document_storage(backend=doc.storage_backend, db=db)
    presigned_url = storage.generate_presigned_download_url(doc.storage_key)
    if presigned_url is not None:
        return {
            "document_id": str(doc.id),
            "file_name": doc.file_name,
            "download_url": presigned_url,
            "expires_in_seconds": settings.R2_PRESIGNED_URL_EXPIRY_SECONDS,
        }

    try:
        file_bytes = storage.download(doc.storage_key)
    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored PDF file not found.",
        ) from exc

    return Response(
        content=file_bytes,
        media_type=doc.mime_type or "application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{doc.file_name}"'},
    )
