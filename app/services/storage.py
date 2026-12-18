import hashlib
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.policy_document_blob import PolicyDocumentBlob


class BaseDocumentStorage(ABC):
    """Common interface for durable policy PDF storage."""

    backend_name: str

    @abstractmethod
    def upload(self, key: str, data: bytes, content_type: str = "application/pdf") -> str:
        """Upload raw bytes under key and return the stored key."""

    @abstractmethod
    def download(self, key: str) -> bytes:
        """Download raw bytes for key."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete object at key."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Return True if object exists at key."""

    @abstractmethod
    def generate_presigned_download_url(
        self,
        key: str,
        expires_in: Optional[int] = None,
    ) -> Optional[str]:
        """Return a short-lived presigned URL if supported, else None."""


class LocalStorage(BaseDocumentStorage):
    """Local filesystem storage for development."""

    backend_name = "local"

    def __init__(self, base_directory: Optional[str] = None) -> None:
        raw_dir = base_directory or settings.DOCUMENT_STORAGE_LOCAL_DIRECTORY
        self.base_dir = Path(raw_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_key(self, key: str) -> Path:
        clean_key = key.lstrip("/\\")
        target = (self.base_dir / clean_key).resolve()
        if not str(target).startswith(str(self.base_dir)):
            raise ValueError("Invalid storage key path.")
        return target

    def upload(self, key: str, data: bytes, content_type: str = "application/pdf") -> str:
        target = self._resolve_key(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def download(self, key: str) -> bytes:
        target = self._resolve_key(key)
        if not target.is_file():
            raise FileNotFoundError(f"Stored file not found for key '{key}'.")
        return target.read_bytes()

    def delete(self, key: str) -> None:
        target = self._resolve_key(key)
        if target.is_file():
            target.unlink()

    def exists(self, key: str) -> bool:
        return self._resolve_key(key).is_file()

    def generate_presigned_download_url(
        self,
        key: str,
        expires_in: Optional[int] = None,
    ) -> Optional[str]:
        return None


class CloudflareR2Storage(BaseDocumentStorage):
    """Cloudflare R2 S3-compatible private object storage."""

    backend_name = "r2"

    def __init__(
        self,
        bucket_name: Optional[str] = None,
        endpoint_url: Optional[str] = None,
        access_key_id: Optional[str] = None,
        secret_access_key: Optional[str] = None,
        region_name: Optional[str] = None,
        default_expiry: Optional[int] = None,
        s3_client: Optional[Any] = None,
    ) -> None:
        self.bucket_name = bucket_name or settings.R2_BUCKET_NAME
        self.endpoint_url = endpoint_url or settings.R2_ENDPOINT_URL
        self.access_key_id = access_key_id or settings.R2_ACCESS_KEY_ID
        self.secret_access_key = secret_access_key or settings.R2_SECRET_ACCESS_KEY
        self.region_name = region_name or settings.R2_REGION
        self.default_expiry = default_expiry or settings.R2_PRESIGNED_URL_EXPIRY_SECONDS
        self._client = s3_client

    @property
    def client(self) -> Any:
        if self._client is None:
            if not all([self.bucket_name, self.endpoint_url, self.access_key_id, self.secret_access_key]):
                raise ValueError("Cloudflare R2 credentials and bucket configuration are incomplete.")
            import boto3
            from botocore.config import Config

            self._client = boto3.client(
                "s3",
                endpoint_url=self.endpoint_url,
                aws_access_key_id=self.access_key_id,
                aws_secret_access_key=self.secret_access_key,
                region_name=self.region_name,
                config=Config(signature_version="s3v4"),
            )
        return self._client

    def upload(self, key: str, data: bytes, content_type: str = "application/pdf") -> str:
        self.client.put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return key

    def download(self, key: str) -> bytes:
        resp = self.client.get_object(Bucket=self.bucket_name, Key=key)
        return resp["Body"].read()

    def delete(self, key: str) -> None:
        self.client.delete_object(Bucket=self.bucket_name, Key=key)

    def exists(self, key: str) -> bool:
        try:
            self.client.head_object(Bucket=self.bucket_name, Key=key)
            return True
        except Exception:
            return False

    def generate_presigned_download_url(
        self,
        key: str,
        expires_in: Optional[int] = None,
    ) -> Optional[str]:
        expiry = expires_in or self.default_expiry
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": key},
            ExpiresIn=expiry,
        )


class PostgresDocumentStorage(BaseDocumentStorage):
    """PostgreSQL BYTEA storage backed by policy_document_blobs."""

    backend_name = "postgres"

    def __init__(
        self,
        db: Optional[Session] = None,
        session_factory=None,
    ) -> None:
        self._db = db
        self._session_factory = session_factory or SessionLocal

    @staticmethod
    def _parse_document_id(key: str) -> UUID:
        return UUID(str(key))

    def upload(self, key: str, data: bytes, content_type: str = "application/pdf") -> str:
        doc_id = self._parse_document_id(key)
        sha256_hex = hashlib.sha256(data).hexdigest()

        def _op(session: Session) -> None:
            blob = PolicyDocumentBlob(
                document_id=doc_id,
                file_data=data,
                sha256=sha256_hex,
                content_type=content_type or "application/pdf",
                file_size=len(data),
            )
            session.merge(blob)
            session.flush()

        if self._db is not None:
            _op(self._db)
        else:
            session = self._session_factory()
            try:
                _op(session)
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()
        return str(doc_id)

    def download(self, key: str) -> bytes:
        doc_id = self._parse_document_id(key)
        session = self._db or self._session_factory()
        try:
            blob = session.scalar(
                select(PolicyDocumentBlob).where(PolicyDocumentBlob.document_id == doc_id)
            )
            if blob is None:
                raise FileNotFoundError(f"Stored blob not found for document '{doc_id}'.")
            return blob.file_data
        finally:
            if self._db is None:
                session.close()

    def delete(self, key: str) -> None:
        doc_id = self._parse_document_id(key)

        def _op(session: Session) -> None:
            session.execute(
                delete(PolicyDocumentBlob).where(PolicyDocumentBlob.document_id == doc_id)
            )
            session.flush()

        if self._db is not None:
            _op(self._db)
        else:
            session = self._session_factory()
            try:
                _op(session)
                session.commit()
            except Exception:
                session.rollback()
                raise
            finally:
                session.close()

    def exists(self, key: str) -> bool:
        try:
            doc_id = self._parse_document_id(key)
        except ValueError:
            return False
        session = self._db or self._session_factory()
        try:
            found = session.scalar(
                select(PolicyDocumentBlob.document_id).where(PolicyDocumentBlob.document_id == doc_id)
            )
            return found is not None
        finally:
            if self._db is None:
                session.close()

    def generate_presigned_download_url(
        self,
        key: str,
        expires_in: Optional[int] = None,
    ) -> Optional[str]:
        return None


def get_document_storage(
    backend: Optional[str] = None,
    db: Optional[Session] = None,
) -> BaseDocumentStorage:
    selected = (backend or settings.DOCUMENT_STORAGE_BACKEND).lower()
    if selected == "postgres":
        return PostgresDocumentStorage(db=db)
    if selected == "r2":
        return CloudflareR2Storage()
    return LocalStorage()
