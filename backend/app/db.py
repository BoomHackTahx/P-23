from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()

engine = create_engine(settings.database_url, pool_pre_ping=True, pool_size=10, max_overflow=20)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Crée l'extension pgvector, les tables et les index (idempotent)."""
    from app import models  # noqa: F401  (enregistre les modèles)

    with engine.begin() as conn:
        # verrou : plusieurs workers uvicorn / celery démarrent en parallèle
        conn.execute(text("SELECT pg_advisory_xact_lock(230023)"))
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(conn)
        # Index ANN HNSW (similarité cosinus) et index plein texte
        conn.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_passages_embedding_hnsw "
            "ON passages USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
        ))
        conn.execute(text("CREATE INDEX IF NOT EXISTS ix_passages_tsv ON passages USING gin (tsv)"))
