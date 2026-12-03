import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.models import Document, Feedback, Passage, RequeteLog
from app.schemas import FeedbackIn, SearchIn, SearchOut, SearchResult
from app.services import search as engine
from app.services.language import detect_language
from app.services.suggest import correct, suggestions

router = APIRouter(prefix="/api/v1", tags=["recherche"])


@router.post("/search", response_model=SearchOut)
def search(body: SearchIn, request: Request, db: Session = Depends(get_db), user=Depends(get_current_user)):
    t0 = time.perf_counter()
    lang = detect_language(body.query)
    filters = engine.SearchFilters(**body.filters.model_dump())
    out = engine.search(db, user, body.query, body.mode, filters, body.top_k, body.rerank, body.group_by_document)

    rows = {}
    if out.hits:
        q = (select(Passage.id, Passage.texte, Passage.langue, Document)
             .join(Document).where(Passage.id.in_([h.passage_id for h in out.hits])))
        rows = {r[0]: r for r in db.execute(q)}

    results = []
    for h in out.hits:
        pid, texte, p_lang, doc = rows[h.passage_id]
        results.append(SearchResult(
            passage_id=pid, document_id=doc.id, titre=doc.titre, extrait=engine.highlight(texte, body.query),
            langue=p_lang or doc.langue, type_fichier=doc.type_fichier, categorie=doc.categorie,
            source=doc.source, url=doc.url, lien=doc.url or f"/api/v1/documents/{doc.id}/file",
            score=round(h.score, 6), rang_semantique=h.rank_semantic, rang_lexical=h.rank_lexical,
            score_rerank=h.rerank_score,
        ))

    correction = None
    if len(results) < 3:
        try:
            correction = correct(db, body.query)
        except Exception:  # noqa: BLE001
            db.rollback()

    latency = round((time.perf_counter() - t0) * 1000, 1)
    log = RequeteLog(
        utilisateur_id=user.id, texte=body.query[:1000], langue_detectee=lang, mode=body.mode,
        filtres=body.filters.model_dump(mode="json", exclude_none=True) or None,
        nb_resultats=len(results), latence_ms=latency,
    )
    db.add(log)
    db.commit()

    return SearchOut(requete_id=log.id, query=body.query, langue_detectee=lang, mode=body.mode, latence_ms=latency,
                     correction=correction, resultats=results, facettes=out.facets)


@router.get("/suggest", response_model=list[str])
def suggest(q: str = Query(..., min_length=1, max_length=200), db: Session = Depends(get_db),
            _=Depends(get_current_user)):
    return suggestions(db, q)


@router.post("/feedback", status_code=201)
def feedback(body: FeedbackIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    req = db.get(RequeteLog, body.requete_id)
    if not req or (req.utilisateur_id != user.id and user.role != "admin"):
        raise HTTPException(404, "Requête introuvable")
    if not db.get(Passage, body.passage_id):
        raise HTTPException(404, "Passage introuvable")
    existing = db.scalar(select(Feedback).where(Feedback.requete_id == body.requete_id,
                                                Feedback.passage_id == body.passage_id))
    if existing:
        existing.note, existing.commentaire = body.note, body.commentaire
    else:
        db.add(Feedback(**body.model_dump()))
    db.commit()
    return {"ok": True}
