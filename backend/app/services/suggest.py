"""Suggestions de requêtes et correction orthographique (F11)."""
import difflib
import re
import time

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models import RequeteLog

_VOCAB: dict = {"words": set(), "loaded_at": 0.0}
_TTL = 600
_WORD = re.compile(r"\w+", re.UNICODE)


def _vocabulary(db: Session) -> set[str]:
    if time.time() - _VOCAB["loaded_at"] > _TTL:
        rows = db.execute(
            text(
                "SELECT word FROM ts_stat('SELECT tsv FROM passages') "
                "WHERE length(word) > 2 ORDER BY ndoc DESC LIMIT 50000"
            )
        )
        _VOCAB["words"] = {r[0] for r in rows}
        _VOCAB["loaded_at"] = time.time()
    return _VOCAB["words"]


def correct(db: Session, query: str) -> str | None:
    vocab = _vocabulary(db)
    if not vocab:
        return None
    changed, out = False, []
    for w in _WORD.findall(query.lower()):
        if len(w) <= 3 or w in vocab or w.isdigit():
            out.append(w)
            continue
        match = difflib.get_close_matches(w, vocab, n=1, cutoff=0.8)
        if match:
            out.append(match[0])
            changed = True
        else:
            out.append(w)
    return " ".join(out) if changed else None


def suggestions(db: Session, prefix: str, limit: int = 8) -> list[str]:
    prefix = prefix.strip().lower()
    if len(prefix) < 2:
        return []
    rows = db.execute(
        select(func.lower(RequeteLog.texte).label("t"), func.count().label("n"))
        .where(func.lower(RequeteLog.texte).startswith(prefix), RequeteLog.nb_resultats > 0)
        .group_by("t")
        .order_by(text("n DESC"))
        .limit(limit)
    )
    return [r.t for r in rows]
