from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import require_role
from app.models import Document, Feedback, Passage, RequeteLog

router = APIRouter(prefix="/api/v1", tags=["statistiques"])


@router.get("/stats")
def stats(days: int = Query(30, ge=1, le=365), db: Session = Depends(get_db), _=Depends(require_role("admin"))):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    in_range = RequeteLog.date >= since

    docs_by_status = dict(db.execute(select(Document.statut, func.count()).group_by(Document.statut)).all())
    docs_by_lang = dict(db.execute(select(func.coalesce(Document.langue, "?"), func.count())
                                   .group_by(Document.langue)).all())

    total, avg_lat, p95, zero = db.execute(
        select(
            func.count(),
            func.avg(RequeteLog.latence_ms),
            func.percentile_cont(0.95).within_group(RequeteLog.latence_ms),
            func.sum(case((RequeteLog.nb_resultats == 0, 1), else_=0)),
        ).where(in_range)
    ).one()

    top = db.execute(
        select(func.lower(RequeteLog.texte).label("t"), func.count().label("n"))
        .where(in_range).group_by("t").order_by(func.count().desc()).limit(20)
    ).all()
    no_result = db.execute(
        select(func.lower(RequeteLog.texte).label("t"), func.count().label("n"))
        .where(in_range, RequeteLog.nb_resultats == 0).group_by("t").order_by(func.count().desc()).limit(20)
    ).all()
    by_lang = dict(db.execute(select(func.coalesce(RequeteLog.langue_detectee, "?"), func.count())
                              .where(in_range).group_by(RequeteLog.langue_detectee)).all())
    by_mode = dict(db.execute(select(RequeteLog.mode, func.count()).where(in_range).group_by(RequeteLog.mode)).all())
    per_day = db.execute(
        select(func.date_trunc("day", RequeteLog.date).label("d"), func.count())
        .where(in_range).group_by("d").order_by("d")
    ).all()

    fb = db.execute(
        select(func.sum(case((Feedback.note > 0, 1), else_=0)), func.sum(case((Feedback.note < 0, 1), else_=0)))
        .select_from(Feedback).join(RequeteLog, RequeteLog.id == Feedback.requete_id).where(in_range)
    ).one()
    queries_with_fb = db.scalar(select(func.count(func.distinct(Feedback.requete_id)))
                                .select_from(Feedback).join(RequeteLog, RequeteLog.id == Feedback.requete_id).where(in_range)) or 0

    return {
        "periode_jours": days,
        "index": {
            "documents": sum(docs_by_status.values()),
            "documents_par_statut": docs_by_status,
            "documents_par_langue": docs_by_lang,
            "passages": db.scalar(select(func.count()).select_from(Passage)),
        },
        "requetes": {
            "total": total,
            "latence_moyenne_ms": round(avg_lat or 0, 1),
            "latence_p95_ms": round(p95 or 0, 1),
            "sans_resultat": zero or 0,
            "taux_sans_resultat": round((zero or 0) / total, 4) if total else 0,
            "par_langue": by_lang,
            "par_mode": by_mode,
            "par_jour": [{"date": d.date().isoformat(), "n": n} for d, n in per_day],
            "frequentes": [{"texte": t, "n": n} for t, n in top],
            "frequentes_sans_resultat": [{"texte": t, "n": n} for t, n in no_result],
        },
        "feedback": {
            "positifs": fb[0] or 0,
            "negatifs": fb[1] or 0,
            "taux_retour": round(queries_with_fb / total, 4) if total else 0,
        },
    }
