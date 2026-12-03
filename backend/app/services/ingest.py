"""Réception d'un document (F1, F12) : validation, hash anti-doublon, stockage, création en base."""
import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import storage
from app.config import get_settings
from app.models import Collection, Document
from app.services.extraction import SUPPORTED_TYPES, normalize_type, validate_content


def get_or_create_collection(db: Session, name: str, owner_id: int | None = None) -> Collection:
    col = db.scalar(select(Collection).where(Collection.nom == name))
    if not col:
        col = Collection(nom=name, proprietaire_id=owner_id, publique=False)
        db.add(col)
        db.flush()
    return col


def ingest_bytes(
    db: Session,
    data: bytes,
    filename: str,
    *,
    collection_id: int | None = None,
    collection_name: str | None = None,
    source: str = "upload",
    url: str | None = None,
    title: str | None = None,
    category: str | None = None,
    user_id: int | None = None,
) -> tuple[Document, bool]:
    """Retourne (document, à_indexer). Un contenu identique dans la même collection n'est pas dupliqué.
    Si `url` (ou le chemin du dossier surveillé) existe déjà avec un autre contenu, le document est mis à jour."""
    s = get_settings()
    ft = normalize_type(filename)
    if ft not in {normalize_type("x." + t) for t in SUPPORTED_TYPES}:
        raise ValueError(f"Type de fichier non supporté : .{ft}")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise ValueError(f"Fichier trop volumineux (max {s.max_upload_mb} Mo)")
    if not data:
        raise ValueError("Fichier vide")
    validate_content(data, ft)

    if collection_id is None:
        collection_id = get_or_create_collection(db, collection_name or "general", user_id).id

    digest = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(Document).where(Document.collection_id == collection_id, Document.hash == digest))
    if existing:
        return existing, False

    source_key = url or (filename if source == "dossier" else None)
    rel = storage.save_file(digest, ft, data)

    if source_key:
        same_source = db.scalar(
            select(Document).where(Document.collection_id == collection_id, Document.url == source_key)
        )
        if same_source:  # modification d'un document existant -> réindexation incrémentale
            same_source.hash, same_source.chemin_fichier, same_source.statut = digest, rel, "en_attente"
            db.commit()
            return same_source, True

    doc = Document(
        titre=(title or filename)[:500],
        source=source,
        url=source_key,
        chemin_fichier=rel,
        type_fichier=ft,
        categorie=category,
        hash=digest,
        collection_id=collection_id,
        cree_par_id=user_id,
        statut="en_attente",
    )
    db.add(doc)
    db.commit()
    return doc, True
