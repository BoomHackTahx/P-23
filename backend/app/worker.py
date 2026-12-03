"""Worker Celery : indexation asynchrone et dossier surveillé."""
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from celery import Celery
from sqlalchemy import delete

from app.config import get_settings

settings = get_settings()
log = logging.getLogger(__name__)

celery_app = Celery("p23", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_default_queue="indexation",
    beat_schedule={
        "purge-logs": {"task": "app.worker.purge_old_logs", "schedule": 24 * 3600},
        "watch-folder": {"task": "app.worker.scan_watch_folder", "schedule": 60},
    },
)


@celery_app.task(name="app.worker.index_document_task", bind=True, max_retries=2)
def index_document_task(self, doc_id: int) -> None:
    from app.db import SessionLocal
    from app.services.indexing import index_document

    with SessionLocal() as db:
        index_document(db, doc_id)


@celery_app.task(name="app.worker.purge_old_logs")
def purge_old_logs() -> int:
    """RGPD : minimisation, suppression des journaux de requêtes au-delà de la durée de conservation."""
    from app.db import SessionLocal
    from app.models import RequeteLog

    limit = datetime.now(timezone.utc) - timedelta(days=settings.log_retention_days)
    with SessionLocal() as db:
        n = db.execute(delete(RequeteLog).where(RequeteLog.date < limit)).rowcount
        db.commit()
    return n


@celery_app.task(name="app.worker.scan_watch_folder")
def scan_watch_folder() -> int:
    """Dossier surveillé (F1) : chaque sous-dossier de WATCH_DIR correspond à une collection."""
    import os

    from app.db import SessionLocal
    from app.services.ingest import ingest_bytes

    watch = os.environ.get("WATCH_DIR")
    if not watch or not Path(watch).is_dir():
        return 0
    count = 0
    with SessionLocal() as db:
        for path in Path(watch).rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(watch)
            collection = rel.parts[0] if len(rel.parts) > 1 else "dossier-surveille"
            try:
                doc, created = ingest_bytes(
                    db, path.read_bytes(), path.name, collection_name=collection, source="dossier"
                )
                if created:
                    index_document_task.delay(doc.id)
                    count += 1
            except ValueError as exc:
                log.warning("Fichier ignoré %s : %s", path, exc)
    return count
