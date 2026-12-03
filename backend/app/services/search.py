"""Recherche sémantique, lexicale et hybride (F6-F10)."""
import html
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Collection, CollectionMembre, Document, Passage, Utilisateur
from app.services.embeddings import get_embedder
from app.services.reranker import get_reranker

_WORD = re.compile(r"\w+", re.UNICODE)


@dataclass
class SearchFilters:
    langues: list[str] | None = None
    categories: list[str] | None = None
    sources: list[str] | None = None
    types_fichier: list[str] | None = None
    collection_ids: list[int] | None = None
    date_min: datetime | None = None
    date_max: datetime | None = None


@dataclass
class Hit:
    passage_id: int
    document_id: int
    score: float
    rank_semantic: int | None = None
    rank_lexical: int | None = None
    rerank_score: float | None = None


@dataclass
class SearchOutput:
    hits: list[Hit]
    facets: dict = field(default_factory=dict)


# ---------------------------------------------------------------- utilitaires

def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def normalize_query(q: str) -> str:
    return re.sub(r"\s+", " ", q).strip()


def rrf_fuse(rankings: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
    """Reciprocal Rank Fusion : score(d) = Σ 1 / (k + rang)."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda x: x[1], reverse=True)


def _tsquery_or(q: str) -> str | None:
    terms = [t for t in _WORD.findall(q.lower()) if len(t) > 1]
    if not terms:
        return None
    return " | ".join(dict.fromkeys(terms))


def highlight(passage: str, query: str, width: int = 320) -> str:
    """Extrait centré sur le premier terme trouvé, échappé HTML, termes entourés de <mark>."""
    terms = {strip_accents(t.lower()) for t in _WORD.findall(query) if len(t) > 2}
    plain = strip_accents(passage.lower())
    start = 0
    for m in _WORD.finditer(plain):
        if m.group() in terms:
            start = max(0, m.start() - width // 3)
            break
    end = min(len(passage), start + width)
    snippet = passage[start:end]
    prefix = "… " if start > 0 else ""
    suffix = " …" if end < len(passage) else ""

    out, last = [], 0
    for m in _WORD.finditer(snippet):
        if strip_accents(m.group().lower()) in terms:
            out.append(html.escape(snippet[last : m.start()]))
            out.append(f"<mark>{html.escape(m.group())}</mark>")
            last = m.end()
    out.append(html.escape(snippet[last:]))
    return prefix + "".join(out) + suffix


# ---------------------------------------------------------------- contrôle d'accès

def readable_collection_ids(db: Session, user: Utilisateur) -> list[int] | None:
    """None = toutes (admin). Sinon : collections publiques, possédées ou partagées."""
    if user.role == "admin":
        return None
    member = select(CollectionMembre.collection_id).where(CollectionMembre.utilisateur_id == user.id)
    rows = db.scalars(
        select(Collection.id).where(
            or_(Collection.publique.is_(True), Collection.proprietaire_id == user.id, Collection.id.in_(member))
        )
    )
    return list(rows)


def _apply_filters(stmt, f: SearchFilters, allowed: list[int] | None):
    stmt = stmt.where(Document.statut == "indexe")
    if allowed is not None:
        stmt = stmt.where(Document.collection_id.in_(allowed or [-1]))
    if f.collection_ids:
        stmt = stmt.where(Document.collection_id.in_(f.collection_ids))
    if f.langues:
        stmt = stmt.where(or_(Passage.langue.in_(f.langues), Document.langue.in_(f.langues)))
    if f.categories:
        stmt = stmt.where(Document.categorie.in_(f.categories))
    if f.sources:
        stmt = stmt.where(Document.source.in_(f.sources))
    if f.types_fichier:
        stmt = stmt.where(Document.type_fichier.in_(f.types_fichier))
    date_col = func.coalesce(Document.date_creation, Document.date_indexation)
    if f.date_min:
        stmt = stmt.where(date_col >= f.date_min)
    if f.date_max:
        stmt = stmt.where(date_col <= f.date_max)
    return stmt


# ---------------------------------------------------------------- recherches

def semantic_ids(db: Session, query: str, f: SearchFilters, allowed, limit: int) -> list[tuple[int, int, float]]:
    qv = get_embedder().embed_query(query)
    dist = Passage.embedding.cosine_distance(qv)
    stmt = select(Passage.id, Passage.document_id, (1 - dist).label("score")).join(Document)
    stmt = _apply_filters(stmt, f, allowed).order_by(dist).limit(limit)
    # ef_search plus large + scan itératif (pgvector >= 0.8) pour garder le top-K malgré les filtres
    db.execute(text("SET LOCAL hnsw.ef_search = 100"))
    try:
        with db.begin_nested():
            db.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    except Exception:  # noqa: BLE001  (pgvector < 0.8)
        pass
    return [(r.id, r.document_id, float(r.score)) for r in db.execute(stmt)]


def lexical_ids(db: Session, query: str, f: SearchFilters, allowed, limit: int) -> list[tuple[int, int, float]]:
    tsq = _tsquery_or(query)
    if not tsq:
        return []
    q = func.to_tsquery("simple", tsq)
    # ts_rank_cd normalisé par la longueur (flag 1|32) : approximation de BM25 sous PostgreSQL
    rank = func.ts_rank_cd(Passage.tsv, q, 33)
    stmt = select(Passage.id, Passage.document_id, rank.label("score")).join(Document).where(Passage.tsv.op("@@")(q))
    stmt = _apply_filters(stmt, f, allowed).order_by(rank.desc()).limit(limit)
    return [(r.id, r.document_id, float(r.score)) for r in db.execute(stmt)]


def search(
    db: Session,
    user: Utilisateur,
    query: str,
    mode: str = "hybrid",
    filters: SearchFilters | None = None,
    top_k: int = 10,
    rerank: bool | None = None,
    group_by_document: bool = True,
) -> SearchOutput:
    s = get_settings()
    f = filters or SearchFilters()
    allowed = readable_collection_ids(db, user)
    query = normalize_query(query)
    n = s.retrieval_top_k

    sem = semantic_ids(db, query, f, allowed, n) if mode in ("semantic", "hybrid") else []
    lex = lexical_ids(db, query, f, allowed, n) if mode in ("lexical", "hybrid") else []

    doc_of = {pid: did for pid, did, _ in sem + lex}
    sem_rank = {pid: i for i, (pid, _, _) in enumerate(sem, 1)}
    lex_rank = {pid: i for i, (pid, _, _) in enumerate(lex, 1)}

    if mode == "hybrid":
        fused = rrf_fuse([[p for p, _, _ in sem], [p for p, _, _ in lex]], k=s.rrf_k)
    else:
        fused = [(p, sc) for p, _, sc in (sem or lex)]

    hits = [Hit(pid, doc_of[pid], sc, sem_rank.get(pid), lex_rank.get(pid)) for pid, sc in fused]

    # Facettes calculées sur l'ensemble des candidats
    facets = _facets(db, [h.document_id for h in hits])

    reranker = get_reranker() if (rerank is None or rerank) else None
    if reranker and hits:
        head = hits[: s.rerank_top_k]
        texts = dict(db.execute(select(Passage.id, Passage.texte).where(Passage.id.in_([h.passage_id for h in head]))).all())
        scores = reranker.scores(query, [texts[h.passage_id] for h in head])
        for h, sc in zip(head, scores):
            h.rerank_score = sc
        hits = sorted(head, key=lambda h: h.rerank_score, reverse=True) + hits[s.rerank_top_k :]

    if group_by_document:
        seen, grouped = set(), []
        for h in hits:
            if h.document_id not in seen:
                seen.add(h.document_id)
                grouped.append(h)
        hits = grouped

    return SearchOutput(hits=hits[:top_k], facets=facets)


def _facets(db: Session, doc_ids: list[int]) -> dict:
    if not doc_ids:
        return {"langue": {}, "type_fichier": {}, "categorie": {}, "source": {}}
    rows = db.execute(
        select(Document.id, Document.langue, Document.type_fichier, Document.categorie, Document.source).where(
            Document.id.in_(set(doc_ids))
        )
    ).all()
    out = {}
    for key, idx in (("langue", 1), ("type_fichier", 2), ("categorie", 3), ("source", 4)):
        out[key] = dict(Counter(r[idx] for r in rows if r[idx]))
    return out
