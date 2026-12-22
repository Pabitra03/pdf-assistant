from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Typed application settings loaded from backend/.env and environment variables."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Application
    app_name: str = "PDF Assistant"
    app_env: str = "development"
    log_level: str = "INFO"

    # Database
    database_url: str = "mysql+pymysql://root@127.0.0.1:3306/doc_intelligence?charset=utf8mb4"

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Storage
    upload_dir: str = "data/uploads"
    chroma_dir: str = "data/chroma"
    chroma_collection_name: str = "document_chunks"
    max_upload_size_mb: int = 20

    # Chunking & embeddings
    embedding_model_name: str = "all-MiniLM-L6-v2"
    embedding_batch_size: int = 32
    chunk_size_tokens: int = 200
    chunk_overlap_tokens: int = 40

    # Retrieval
    retrieval_top_k: int = 5

    # LLM
    llm_provider: str = "groq"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_timeout_seconds: int = 30

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def upload_dir_path(self) -> Path:
        path = Path(self.upload_dir)
        return path if path.is_absolute() else BACKEND_DIR / path

    @property
    def chroma_dir_path(self) -> Path:
        path = Path(self.chroma_dir)
        return path if path.is_absolute() else BACKEND_DIR / path

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
