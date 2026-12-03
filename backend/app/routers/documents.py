import ipaddress
import socket
from urllib.parse import urljoin, urlparse

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import storage
from app.config import get_settings
from app.db import get_db
from app.deps import get_current_user, require_role
from app.models import Collection, Document
from app.routers.collections import can_manage
from app.schemas import DocumentOut, DocumentUrlIn, ReindexIn
from app.services.indexing import enqueue_indexing
from app.services.ingest import ingest_bytes
from app.services.search import readable_collection_ids

router = APIRouter(prefix="/api/v1", tags=["documents"])

_CT_EXT = {"application/pdf": "pdf", "text/html": "html", "text/plain": "txt", "text/markdown": "md", "text/csv": "csv",
           "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx"}
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_MAX_URL_REDIRECTS = 5


def _target_collection(db: Session, user, collection_id: int | None) -> int | None:
    if collection_id is None:
        return None
    col = db.get(Collection, collection_id)
    if not col:
        raise HTTPException(404, "Collection introuvable")
    if not can_manage(user, col):
        raise HTTPException(403, "Droits insuffisants sur cette collection")
    return col.id


def _readable_document(db: Session, doc_id: int, user) -> Document:
    doc = db.get(Document, doc_id)
    allowed = readable_collection_ids(db, user)
    if not doc or (allowed is not None and doc.collection_id not in allowed):
        raise HTTPException(404, "Document introuvable")
    return doc


@router.post("/documents", response_model=DocumentOut, status_code=201)
def upload_document(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    collection_id: int | None = Form(None),
    categorie: str | None = Form(None),
    titre: str | None = Form(None),
    db: Session = Depends(get_db),
    user=Depends(require_role("editeur")),
):
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    data = file.file.read(max_bytes + 1)
    col_id = _target_collection(db, user, collection_id)
    try:
        doc, to_index = ingest_bytes(db, data, file.filename or "document.txt", collection_id=col_id,
                                     collection_name=None if col_id else "general", title=titre,
                                     category=categorie, user_id=user.id)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if to_index:
        enqueue_indexing(doc.id, background)
    return doc


def _check_public_url(url: str) -> None:
    """Protection SSRF : uniquement http(s) vers des adresses publiques."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise HTTPException(422, "URL invalide")
    try:
        infos = socket.getaddrinfo(p.hostname, None)
    except socket.gaierror:
        raise HTTPException(422, "Hôte introuvable")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise HTTPException(422, "Adresse non autorisée")


def _fetch_public_url(client: httpx.Client, url: str) -> tuple[str, httpx.Response]:
    current_url = url
    for redirects_followed in range(_MAX_URL_REDIRECTS + 1):
        _check_public_url(current_url)
        response = client.get(current_url, headers={"User-Agent": "P23-Indexer/1.0"})
        if response.status_code not in _REDIRECT_STATUSES:
            response.raise_for_status()
            return current_url, response
        if redirects_followed == _MAX_URL_REDIRECTS:
            raise HTTPException(422, "Trop de redirections")
        location = response.headers.get("location")
        if not location:
            raise HTTPException(422, "Redirection sans destination")
        current_url = urljoin(current_url, location)
    raise HTTPException(422, "Trop de redirections")


@router.post("/documents/url", response_model=DocumentOut, status_code=201)
def import_url(body: DocumentUrlIn, background: BackgroundTasks, db: Session = Depends(get_db),
               user=Depends(require_role("editeur"))):
    col_id = _target_collection(db, user, body.collection_id)
    max_bytes = get_settings().max_upload_mb * 1024 * 1024
    try:
        with httpx.Client(timeout=20, follow_redirects=False) as client:
            final_url, r = _fetch_public_url(client, body.url)
    except httpx.HTTPError as exc:
        raise HTTPException(422, f"Téléchargement impossible : {exc}")
    if len(r.content) > max_bytes:
        raise HTTPException(422, "Fichier trop volumineux")
    ct = r.headers.get("content-type", "").split(";")[0].strip()
    ext = _CT_EXT.get(ct) or urlparse(final_url).path.rsplit(".", 1)[-1].lower() or "html"
    name = (urlparse(final_url).path.rsplit("/", 1)[-1] or "page").rsplit(".", 1)[0] + "." + ext
    try:
        doc, to_index = ingest_bytes(db, r.content, name, collection_id=col_id,
                                     collection_name=None if col_id else "general", source="url",
                                     url=final_url, category=body.categorie, user_id=user.id)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    if to_index:
        enqueue_indexing(doc.id, background)
    return doc


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    collection_id: int | None = None,
    statut: str | None = None,
    q: str | None = Query(None, description="Filtre sur le titre"),
    limit: int = Query(50, le=500),
    offset: int = 0,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    stmt = select(Document)
    allowed = readable_collection_ids(db, user)
    if allowed is not None:
        stmt = stmt.where(Document.collection_id.in_(allowed or [-1]))
    if collection_id:
        stmt = stmt.where(Document.collection_id == collection_id)
    if statut:
        stmt = stmt.where(Document.statut == statut)
    if q:
        stmt = stmt.where(Document.titre.ilike(f"%{q}%"))
    return db.scalars(stmt.order_by(Document.id.desc()).limit(limit).offset(offset)).all()


@router.get("/documents/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    return _readable_document(db, doc_id, user)


@router.get("/documents/{doc_id}/file")
def download_document(doc_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    doc = _readable_document(db, doc_id, user)
    if not doc.chemin_fichier:
        raise HTTPException(404, "Fichier source indisponible")
    filename = f"{doc.titre[:80]}.{doc.type_fichier}".replace("/", "_")
    return FileResponse(storage.file_path(doc.chemin_fichier), filename=filename)


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: int, db: Session = Depends(get_db), user=Depends(require_role("editeur"))):
    doc = _readable_document(db, doc_id, user)
    if not can_manage(user, doc.collection) and doc.cree_par_id != user.id:
        raise HTTPException(403, "Droits insuffisants")
    path = doc.chemin_fichier
    db.delete(doc)  # passages supprimés en cascade
    db.commit()
    if path and not db.scalar(select(func.count()).where(Document.chemin_fichier == path)):
        storage.delete_file(path)


@router.post("/reindex")
def reindex(body: ReindexIn, background: BackgroundTasks, db: Session = Depends(get_db),
            _=Depends(require_role("admin"))):
    stmt = select(Document.id)
    if body.document_ids:
        stmt = stmt.where(Document.id.in_(body.document_ids))
    if body.collection_id:
        stmt = stmt.where(Document.collection_id == body.collection_id)
    if body.only_errors:
        stmt = stmt.where(Document.statut == "erreur")
    ids = list(db.scalars(stmt))
    for doc_id in ids:
        enqueue_indexing(doc_id, background)
    return {"documents_en_file": len(ids)}
