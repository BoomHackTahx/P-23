"""Service d'embeddings (F5).

- `sentence-transformers` : modèle multilingue (multilingual-e5 par défaut, BGE-M3 possible).
  Les modèles e5 attendent les préfixes « query: » / « passage: ».
- `hash` : embeddings déterministes sans modèle (n-grammes de caractères hachés),
  utilisés uniquement pour les tests et la CI. Pas de capacité cross-lingue.
"""
import hashlib
import re
import threading
from functools import lru_cache

import numpy as np

from app.config import get_settings


class EmbeddingProvider:
    dim: int

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        raise NotImplementedError

    def embed_query(self, text: str) -> list[float]:
        raise NotImplementedError


class SentenceTransformerProvider(EmbeddingProvider):
    def __init__(self, model_name: str, batch_size: int):
        from sentence_transformers import SentenceTransformer

        self.model = SentenceTransformer(model_name, device="cpu")
        self.dim = self.model.get_sentence_embedding_dimension()
        self.batch_size = batch_size
        self.is_e5 = "e5" in model_name.lower()
        self._lock = threading.Lock()

    def _encode(self, texts: list[str]) -> list[list[float]]:
        with self._lock:
            vecs = self.model.encode(
                texts, batch_size=self.batch_size, normalize_embeddings=True, show_progress_bar=False
            )
        return vecs.tolist()

    def embed_passages(self, texts):
        if self.is_e5:
            texts = [f"passage: {t}" for t in texts]
        return self._encode(texts)

    def embed_query(self, text):
        return self._encode([f"query: {text}" if self.is_e5 else text])[0]


class HashProvider(EmbeddingProvider):
    def __init__(self, dim: int):
        self.dim = dim

    def _vec(self, text: str) -> list[float]:
        v = np.zeros(self.dim, dtype=np.float32)
        t = " " + re.sub(r"\s+", " ", text.lower()) + " "
        for n in (3, 4):
            for i in range(len(t) - n + 1):
                h = int.from_bytes(hashlib.md5(t[i : i + n].encode()).digest()[:4], "little")
                v[h % self.dim] += 1.0 if (h >> 31) & 1 else -1.0
        norm = np.linalg.norm(v)
        return (v / norm if norm else v).tolist()

    def embed_passages(self, texts):
        return [self._vec(t) for t in texts]

    def embed_query(self, text):
        return self._vec(text)


@lru_cache
def get_embedder() -> EmbeddingProvider:
    s = get_settings()
    if s.embedding_provider == "hash":
        return HashProvider(s.embedding_dim)
    provider = SentenceTransformerProvider(s.embedding_model, s.embedding_batch_size)
    if provider.dim != s.embedding_dim:
        raise RuntimeError(
            f"EMBEDDING_DIM={s.embedding_dim} mais le modèle {s.embedding_model} produit {provider.dim} dimensions"
        )
    return provider
