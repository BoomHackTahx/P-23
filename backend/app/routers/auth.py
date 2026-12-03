from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.deps import get_current_user
from app.limiter import limiter
from app.models import Utilisateur
from app.schemas import LoginIn, TokenOut, UserOut
from app.security import create_access_token, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
@limiter.limit("10/minute")
def login(request: Request, body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(Utilisateur).where(Utilisateur.email == body.email.lower()))
    if not user or not user.actif or not verify_password(body.password, user.mot_de_passe_hash):
        raise HTTPException(401, "Identifiants invalides")
    return TokenOut(access_token=create_access_token(user.id, user.role), role=user.role, email=user.email)


@router.get("/me", response_model=UserOut)
def me(user: Utilisateur = Depends(get_current_user)):
    return user
