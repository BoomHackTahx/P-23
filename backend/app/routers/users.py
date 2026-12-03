from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user, require_role
from app.models import CleApi, Utilisateur
from app.schemas import ApiKeyCreated, ApiKeyIn, ApiKeyOut, UserIn, UserOut, UserUpdate
from app.security import generate_api_key, hash_password

router = APIRouter(prefix="/api/v1", tags=["utilisateurs"])


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _=Depends(require_role("admin"))):
    return db.scalars(select(Utilisateur).order_by(Utilisateur.id)).all()


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db), _=Depends(require_role("admin"))):
    email = body.email.lower()
    if db.scalar(select(Utilisateur).where(Utilisateur.email == email)):
        raise HTTPException(409, "Email déjà utilisé")
    user = Utilisateur(
        email=email, mot_de_passe_hash=hash_password(body.password), role=body.role,
        langue_interface=body.langue_interface,
    )
    db.add(user)
    db.commit()
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: int, body: UserUpdate, db: Session = Depends(get_db), admin=Depends(require_role("admin"))):
    user = db.get(Utilisateur, user_id)
    if not user:
        raise HTTPException(404, "Utilisateur introuvable")
    if user.id == admin.id and (body.role not in (None, "admin") or body.actif is False):
        raise HTTPException(400, "Impossible de retirer ses propres droits d'administration")
    if body.role is not None:
        user.role = body.role
    if body.actif is not None:
        user.actif = body.actif
    if body.password:
        user.mot_de_passe_hash = hash_password(body.password)
    db.commit()
    return user


@router.delete("/users/{user_id}", status_code=204)
def delete_user(user_id: int, db: Session = Depends(get_db), admin=Depends(require_role("admin"))):
    """Droit à l'effacement (RGPD) : supprime le compte ; ses journaux sont anonymisés (SET NULL)."""
    user = db.get(Utilisateur, user_id)
    if not user:
        raise HTTPException(404, "Utilisateur introuvable")
    if user.id == admin.id:
        raise HTTPException(400, "Impossible de supprimer son propre compte")
    db.delete(user)
    db.commit()


# ----- clés d'API (par utilisateur)

@router.get("/api-keys", response_model=list[ApiKeyOut])
def list_keys(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return db.scalars(select(CleApi).where(CleApi.utilisateur_id == user.id).order_by(CleApi.id)).all()


@router.post("/api-keys", response_model=ApiKeyCreated, status_code=201)
def create_key(body: ApiKeyIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    raw, prefix, hashed = generate_api_key()
    key = CleApi(utilisateur_id=user.id, nom=body.nom, prefixe=prefix, cle_hachee=hashed,
                 quota=body.quota, expiration=body.expiration)
    db.add(key)
    db.commit()
    return ApiKeyCreated(**ApiKeyOut.model_validate(key).model_dump(), cle=raw)


@router.delete("/api-keys/{key_id}", status_code=204)
def revoke_key(key_id: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    key = db.get(CleApi, key_id)
    if not key or (key.utilisateur_id != user.id and user.role != "admin"):
        raise HTTPException(404, "Clé introuvable")
    key.revoquee = True
    db.commit()
