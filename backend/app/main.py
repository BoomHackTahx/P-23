import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.db import SessionLocal, engine, init_db
from app.limiter import limiter
from app.models import Utilisateur
from app.routers import auth, collections, documents, search, stats, users
from app.security import hash_password

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
settings = get_settings()


def bootstrap_admin() -> None:
    with SessionLocal() as db:
        if not db.scalar(select(Utilisateur).where(Utilisateur.role == "admin")):
            db.add(Utilisateur(email=settings.admin_email.lower(), mot_de_passe_hash=hash_password(settings.admin_password),
                               role="admin"))
            try:
                db.commit()
            except IntegrityError:  # créé en parallèle par un autre worker
                db.rollback()
                return
            logging.getLogger("p23").warning("Compte admin créé : %s (changez le mot de passe)", settings.admin_email)


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    bootstrap_admin()
    if settings.embedding_provider != "hash":
        # préchargement du modèle pour éviter la latence de la première requête
        from app.services.embeddings import get_embedder

        get_embedder()
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Recherche sémantique, lexicale et hybride multilingue (fr, en, mg, es, ar).",
    lifespan=lifespan,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth, users, collections, documents, search, stats):
    app.include_router(r.router)

try:
    from prometheus_fastapi_instrumentator import Instrumentator

    Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
except ImportError:
    pass


@app.get("/health", tags=["système"])
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}
