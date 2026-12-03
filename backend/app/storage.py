"""Stockage des documents sources sur le système de fichiers (volume Docker)."""
from pathlib import Path

from app.config import get_settings


def _root() -> Path:
    root = Path(get_settings().storage_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root


def save_file(file_hash: str, file_type: str, data: bytes) -> str:
    sub = _root() / file_hash[:2]
    sub.mkdir(exist_ok=True)
    path = sub / f"{file_hash}.{file_type}"
    if not path.exists():
        path.write_bytes(data)
    return str(path.relative_to(_root()))


def read_file(rel_path: str) -> bytes:
    return (_root() / rel_path).read_bytes()


def file_path(rel_path: str) -> Path:
    p = (_root() / rel_path).resolve()
    if _root().resolve() not in p.parents:
        raise ValueError("Chemin invalide")
    return p


def delete_file(rel_path: str) -> None:
    try:
        file_path(rel_path).unlink(missing_ok=True)
    except ValueError:
        pass
