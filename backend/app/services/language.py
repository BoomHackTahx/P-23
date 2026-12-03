"""Détection de langue (F3). langdetect gère fr, en, es, ar ; le malgache est
détecté par une heuristique lexicale car il n'est pas couvert par langdetect."""
import re

from langdetect import DetectorFactory, LangDetectException, detect_langs

DetectorFactory.seed = 0

SUPPORTED = {"fr", "en", "mg", "es", "ar"}

_MG_WORDS = {
    "ny", "sy", "amin", "ary", "dia", "fa", "izay", "tsy", "ho", "an", "ireo", "eto", "azy",
    "manao", "hoe", "koa", "mba", "raha", "tamin", "noho", "mila", "teny", "olona", "fianarana",
    "fanontaniana", "tenimiafina", "ahoana", "aho", "ianao", "isika", "izy", "misy", "momba",
}
_WORD = re.compile(r"[^\W\d_]+", re.UNICODE)


def _malagasy_score(text: str) -> float:
    words = [w.lower() for w in _WORD.findall(text)]
    if not words:
        return 0.0
    hits = sum(1 for w in words if w in _MG_WORDS)
    return hits / len(words)


def detect_language(text: str, default: str | None = None) -> str | None:
    sample = text[:5000].strip()
    if not sample:
        return default
    if _malagasy_score(sample) >= 0.12:
        return "mg"
    try:
        langs = detect_langs(sample)
    except LangDetectException:
        return default
    best = langs[0]
    # Requêtes courtes : on accepte un score plus faible
    threshold = 0.5 if len(sample) > 40 else 0.3
    if best.prob < threshold:
        return default
    return best.lang.split("-")[0]
