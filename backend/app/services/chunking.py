"""Découpage en passages (F4) : 200 à 400 tokens, chevauchement ~15 %.

Le comptage utilise une tokenisation approximative (mots + ponctuation), ce qui
évite de charger le tokenizer du modèle lors de l'indexation. Le découpage
respecte autant que possible les frontières de paragraphes puis de phrases.
"""
import re
from dataclasses import dataclass

_TOKEN = re.compile(r"\w+|[^\w\s]", re.UNICODE)
_SENT = re.compile(r"(?<=[.!?؟。])\s+")


@dataclass
class Chunk:
    position: int
    text: str
    n_tokens: int


def count_tokens(text: str) -> int:
    return len(_TOKEN.findall(text))


def _units(text: str) -> list[str]:
    """Paragraphes, eux-mêmes découpés en phrases s'ils sont trop longs."""
    units: list[str] = []
    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        units.extend(s.strip() for s in _SENT.split(para) if s.strip())
    return units


def _split_long(unit: str, max_tokens: int) -> list[str]:
    words = unit.split()
    out, cur = [], []
    for w in words:
        cur.append(w)
        if count_tokens(" ".join(cur)) >= max_tokens:
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def chunk_text(text: str, size: int = 300, overlap_ratio: float = 0.15, min_size: int = 200) -> list[Chunk]:
    max_size = max(size, min(400, int(size * 1.33)))
    overlap = int(size * overlap_ratio)

    units: list[tuple[str, int]] = []
    for u in _units(text):
        n = count_tokens(u)
        if n > max_size:
            units.extend((p, count_tokens(p)) for p in _split_long(u, size))
        else:
            units.append((u, n))

    chunks: list[Chunk] = []
    cur: list[tuple[str, int]] = []
    cur_n = 0
    n_tail = 0  # nombre d'unités de chevauchement en tête de `cur`
    for unit, n in units:
        if cur and cur_n + n > max_size and cur_n >= min(min_size, size):
            chunks.append(Chunk(len(chunks), " ".join(u for u, _ in cur), cur_n))
            # chevauchement : on reprend les dernières unités jusqu'à ~overlap tokens
            tail, tail_n = [], 0
            for u, un in reversed(cur):
                if tail_n + un > overlap and tail:
                    break
                tail.insert(0, (u, un))
                tail_n += un
            if tail_n >= cur_n:  # éviter une boucle si une seule grosse unité
                tail, tail_n = [], 0
            cur, cur_n, n_tail = tail, tail_n, len(tail)
        cur.append((unit, n))
        cur_n += n

    if cur and len(cur) > n_tail:
        new_units = cur[n_tail:]
        new_n = sum(un for _, un in new_units)
        if chunks and new_n < min_size // 2:
            # petit reliquat : fusion avec le passage précédent (sans dupliquer le chevauchement)
            last = chunks[-1]
            merged = last.text + " " + " ".join(u for u, _ in new_units)
            chunks[-1] = Chunk(last.position, merged, count_tokens(merged))
        else:
            chunks.append(Chunk(len(chunks), " ".join(u for u, _ in cur), cur_n))
    return chunks
