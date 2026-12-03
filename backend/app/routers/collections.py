from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_role
from app.models import Collection, CollectionMembre, Document, Utilisateur
from app.schemas import CollectionIn, CollectionOut, MemberIn
from app.services.search import readable_collection_ids

router = APIRouter(prefix="/api/v1/collections", tags=["collections"])


def can_manage(user: Utilisateur, col: Collection) -> bool:
    return user.role == "admin" or (user.role == "editeur" and col.proprietaire_id == user.id)


def get_managed_collection(db: Session, col_id: int, user: Utilisateur) -> Collection:
    col = db.get(Collection, col_id)
    if not col:
        raise HTTPException(404, "Collection introuvable")
    if not can_manage(user, col):
        raise HTTPException(403, "Droits insuffisants sur cette collection")
    return col


@router.get("", response_model=list[CollectionOut])
def list_collections(db: Session = Depends(get_db), user=Depends(get_current_user)):
    allowed = readable_collection_ids(db, user)
    counts = (
        select(Document.collection_id, func.count().label("n")).group_by(Document.collection_id).subquery()
    )
    stmt = select(Collection, func.coalesce(counts.c.n, 0)).outerjoin(counts, counts.c.collection_id == Collection.id)
    if allowed is not None:
        stmt = stmt.where(Collection.id.in_(allowed or [-1]))
    out = []
    for col, n in db.execute(stmt.order_by(Collection.nom)):
        o = CollectionOut.model_validate(col)
        o.nb_documents = n
        out.append(o)
    return out


@router.post("", response_model=CollectionOut, status_code=201)
def create_collection(body: CollectionIn, db: Session = Depends(get_db), user=Depends(require_role("editeur"))):
    if db.scalar(select(Collection).where(Collection.nom == body.nom)):
        raise HTTPException(409, "Une collection porte déjà ce nom")
    col = Collection(nom=body.nom, description=body.description, publique=body.publique, proprietaire_id=user.id)
    db.add(col)
    db.commit()
    return col


@router.patch("/{col_id}", response_model=CollectionOut)
def update_collection(col_id: int, body: CollectionIn, db: Session = Depends(get_db), user=Depends(require_role("editeur"))):
    col = get_managed_collection(db, col_id, user)
    col.nom, col.description, col.publique = body.nom, body.description, body.publique
    db.commit()
    return col


@router.delete("/{col_id}", status_code=204)
def delete_collection(col_id: int, db: Session = Depends(get_db), user=Depends(require_role("editeur"))):
    col = get_managed_collection(db, col_id, user)
    db.delete(col)
    db.commit()


@router.post("/{col_id}/membres", status_code=204)
def add_member(col_id: int, body: MemberIn, db: Session = Depends(get_db), user=Depends(require_role("editeur"))):
    get_managed_collection(db, col_id, user)
    if not db.get(Utilisateur, body.utilisateur_id):
        raise HTTPException(404, "Utilisateur introuvable")
    exists = db.scalar(select(CollectionMembre).where(
        CollectionMembre.collection_id == col_id, CollectionMembre.utilisateur_id == body.utilisateur_id))
    if not exists:
        db.add(CollectionMembre(collection_id=col_id, utilisateur_id=body.utilisateur_id))
        db.commit()


@router.delete("/{col_id}/membres/{user_id}", status_code=204)
def remove_member(col_id: int, user_id: int, db: Session = Depends(get_db), user=Depends(require_role("editeur"))):
    get_managed_collection(db, col_id, user)
    m = db.scalar(select(CollectionMembre).where(
        CollectionMembre.collection_id == col_id, CollectionMembre.utilisateur_id == user_id))
    if m:
        db.delete(m)
        db.commit()
