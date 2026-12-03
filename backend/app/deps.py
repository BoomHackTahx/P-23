from datetime import date, datetime, timezone

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import CleApi, Utilisateur
from app.security import decode_access_token, hash_api_key

bearer = HTTPBearer(auto_error=False)
ROLES = {"lecteur": 0, "editeur": 1, "admin": 2}


def _check_api_quota(cle: CleApi) -> None:
    """Quota journalier par clé, compté dans Redis (ignoré si Redis indisponible)."""
    try:
        import redis

        r = redis.Redis.from_url(get_settings().redis_url, socket_timeout=0.2)
        key = f"quota:{cle.id}:{date.today().isoformat()}"
        n = r.incr(key)
        if n == 1:
            r.expire(key, 86400)
        if n > cle.quota:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Quota de la clé d'API dépassé")
    except HTTPException:
        raise
    except Exception:
        pass


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    x_api_key: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> Utilisateur:
    if x_api_key:
        cle = db.scalar(select(CleApi).where(CleApi.cle_hachee == hash_api_key(x_api_key)))
        if not cle or cle.revoquee or (cle.expiration and cle.expiration < datetime.now(timezone.utc)):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Clé d'API invalide")
        _check_api_quota(cle)
        user = db.get(Utilisateur, cle.utilisateur_id)
    elif creds:
        try:
            payload = decode_access_token(creds.credentials)
        except jwt.PyJWTError:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Jeton invalide ou expiré")
        user = db.get(Utilisateur, int(payload["sub"]))
    else:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentification requise")

    if not user or not user.actif:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Utilisateur inactif")
    return user


def require_role(min_role: str):
    def checker(user: Utilisateur = Depends(get_current_user)) -> Utilisateur:
        if ROLES.get(user.role, -1) < ROLES[min_role]:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Droits insuffisants")
        return user

    return checker
