"""Reclassement par cross-encoder (F9, optionnel)."""
import threading
from functools import lru_cache

from app.config import get_settings


class Reranker:
    def __init__(self, model_name: str):
        from sentence_transformers import CrossEncoder

        self.model = CrossEncoder(model_name, device="cpu", max_length=512)
        self._lock = threading.Lock()

    def scores(self, query: str, texts: list[str]) -> list[float]:
        if not texts:
            return []
        with self._lock:
            return [float(s) for s in self.model.predict([(query, t) for t in texts], batch_size=16)]


@lru_cache
def get_reranker() -> Reranker | None:
    s = get_settings()
    if not s.reranker_enabled:
        return None
    return Reranker(s.reranker_model)
