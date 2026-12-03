from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "P23 - Moteur de recherche sémantique"
    environment: str = "dev"

    database_url: str = "postgresql+psycopg://p23:p23@localhost:5432/p23"
    redis_url: str = "redis://localhost:6379/0"

    # sync = indexation dans le process API (dev) ; celery = worker asynchrone
    indexing_mode: str = "celery"

    storage_dir: str = "./data/files"
    max_upload_mb: int = 50

    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 12

    # sentence-transformers | hash (hash = sans modèle, tests / CI uniquement)
    embedding_provider: str = "sentence-transformers"
    embedding_model: str = "intfloat/multilingual-e5-small"
    embedding_dim: int = 384
    embedding_batch_size: int = 32

    reranker_enabled: bool = False
    reranker_model: str = "BAAI/bge-reranker-v2-m3"

    chunk_size_tokens: int = 300
    chunk_overlap_ratio: float = 0.15

    retrieval_top_k: int = 50
    rerank_top_k: int = 20
    rrf_k: int = 60

    rate_limit: str = "120/minute"
    cors_origins: str = "http://localhost:3000"

    admin_email: str = "admin@p23.local"
    admin_password: str = "admin1234"

    log_retention_days: int = 90


@lru_cache
def get_settings() -> Settings:
    return Settings()
