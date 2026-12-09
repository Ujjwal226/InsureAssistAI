from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    APP_NAME: str = "InsureAssist AI"
    APP_ENV: str = "development"
    DEBUG: bool = True

    DATABASE_URL: str

    GROQ_API_KEY: str
    GROQ_MODEL: str = "openai/gpt-oss-20b"

    JWT_SECRET: str

    EMBEDDING_MODEL: str = (
        "sentence-transformers/all-MiniLM-L6-v2"
    )

    CHROMA_DIRECTORY: str = "./chroma_db"
    VECTOR_BACKEND: str = "chroma"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"
    )


settings = Settings()