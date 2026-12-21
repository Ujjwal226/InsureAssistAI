from typing import Literal, Optional

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    APP_NAME: str = "InsureAssist AI"
    APP_ENV: str = "development"
    DEBUG: bool = True
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    RATE_LIMIT_PER_MINUTE: int = 60

    DATABASE_URL: str

    GROQ_API_KEY: str
    GROQ_MODEL: str = "openai/gpt-oss-20b"

    JWT_SECRET: str
    API_KEY: str = "dev-local-api-key"
    REFRESH_COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"

    EMBEDDING_MODEL: str = (
        "sentence-transformers/all-MiniLM-L6-v2"
    )
    EMBEDDING_BACKEND: str = "fastembed"
    ACTIVE_EMBEDDING_TABLE: str = "policy_chunks"

    CHROMA_DIRECTORY: str = "./chroma_db"
    VECTOR_BACKEND: str = "chroma"

    DOCUMENT_STORAGE_BACKEND: str = "local"
    DOCUMENT_STORAGE_LOCAL_DIRECTORY: str = "./uploads/policies"
    R2_ACCOUNT_ID: Optional[str] = None
    R2_ACCESS_KEY_ID: Optional[str] = None
    R2_SECRET_ACCESS_KEY: Optional[str] = None
    R2_BUCKET_NAME: Optional[str] = None
    R2_ENDPOINT_URL: Optional[str] = None
    BREVO_API_KEY: str | None = None
    R2_REGION: str = "auto"
    R2_PRESIGNED_URL_EXPIRY_SECONDS: int = 300

    SMTP_HOST: Optional[str] = None
    SMTP_PORT: int = 587
    SMTP_USER: Optional[str] = None
    SMTP_PASSWORD: Optional[str] = None
    SMTP_FROM_EMAIL: Optional[str] = None
    FRONTEND_URL: str = "http://localhost:5173"

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.APP_ENV.lower() == "production":
            if not self.API_KEY or self.API_KEY in {"dev-local-api-key", "change-me", "your-secure-api-key"}:
                raise ValueError("API_KEY must be set to a secure value in production.")
            if (
                not self.JWT_SECRET
                or len(self.JWT_SECRET.encode("utf-8")) < 32
                or self.JWT_SECRET in {"change-me", "secret", "dev-secret", "your-jwt-secret"}
            ):
                raise ValueError("JWT_SECRET must be at least 32 bytes and set to a secure value in production.")
        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


settings = Settings()