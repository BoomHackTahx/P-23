"""Pipeline d'indexation : extraction -> langue -> chunking -> embeddings -> stockage."""
import logging
from datetime import datetime, timezone

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app import storage
from app.config import get_settings
from app.models import Document, Passage
from app.services.chunking import chunk_text
from app.services.embeddings import get_embedder
from app.services.extraction import extract
from app.services.language import detect_language

log = logging.getLogger(__name__)


def index_document(db: Session, doc_id: int) -> None:
    s = get_settings()
    doc = db.get(Document, doc_id)
    if not doc:
        log.warning("Document %s introuvable", doc_id)
        return

    doc.statut, doc.erreur = "en_cours", None
    db.commit()
    try:
        data = storage.read_file(doc.chemin_fichier)
        ex = extract(data, doc.type_fichier)
        if not ex.text:
            raise ValueError("Aucun texte extrait (document scanné ? OCR requis)")

        # titre par défaut = nom de fichier -> remplacé par le titre extrait s'il existe
        if ex.title and (not doc.titre or doc.titre.lower().endswith("." + doc.type_fichier)):
            doc.titre = ex.title[:500]
        doc.auteur = doc.auteur or ex.author
        doc.date_creation = doc.date_creation or ex.created
        doc.langue = detect_language(ex.text, default=doc.langue)

        chunks = chunk_text(ex.text, size=s.chunk_size_tokens, overlap_ratio=s.chunk_overlap_ratio)
        embedder = get_embedder()
        passages: list[Passage] = []
        bs = s.embedding_batch_size * 4
        for i in range(0, len(chunks), bs):
            batch = chunks[i : i + bs]
            vectors = embedder.embed_passages([c.text for c in batch])
            for c, v in zip(batch, vectors):
                passages.append(
                    Passage(
                        document_id=doc.id,
                        position=c.position,
                        texte=c.text,
                        langue=detect_language(c.text, default=doc.langue) if len(c.text) > 80 else doc.langue,
                        embedding=v,
                        nb_tokens=c.n_tokens,
                    )
                )

        # Réindexation : remplacement atomique des passages
        db.execute(delete(Passage).where(Passage.document_id == doc.id))
        db.add_all(passages)
        doc.nb_passages = len(passages)
        doc.statut = "indexe"
        doc.date_indexation = datetime.now(timezone.utc)
        db.commit()
        log.info("Document %s indexé : %s passages", doc.id, len(passages))
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        doc = db.get(Document, doc_id)
        doc.statut, doc.erreur = "erreur", str(exc)[:2000]
        db.commit()
        log.exception("Échec d'indexation du document %s", doc_id)


def enqueue_indexing(doc_id: int, background=None) -> None:
    """Envoie l'indexation au worker Celery, ou l'exécute en tâche de fond FastAPI (mode sync)."""
    if get_settings().indexing_mode == "celery":
        from app.worker import index_document_task

        index_document_task.delay(doc_id)
        return

    def run():
        from app.db import SessionLocal

        with SessionLocal() as db:
            index_document(db, doc_id)

    if background is not None:
        background.add_task(run)
    else:
        run()
