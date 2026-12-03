from slowapi import Limiter
from slowapi.util import get_remote_address

from app.config import get_settings

s = get_settings()
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[s.rate_limit],
    storage_uri=s.redis_url if s.environment != "test" else "memory://",
    swallow_errors=True,  # Redis indisponible : pas de blocage des requêtes
)
