import jwt
from jwt import InvalidTokenError
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings

settings = get_settings()


def exempt_non_demo_request(request) -> bool:
    """Only valid public-demo JWTs consume the strict per-IP AI budget."""
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        return True
    try:
        payload = jwt.decode(
            authorization.split(" ", 1)[1],
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except (InvalidTokenError, IndexError):
        return True
    return not bool(payload.get("is_demo"))

def client_address(request) -> str:
    """Rate-limit key: the trusted proxy's client header when configured, else the socket peer."""
    if settings.TRUSTED_CLIENT_IP_HEADER:
        forwarded = request.headers.get(settings.TRUSTED_CLIENT_IP_HEADER, "")
        first = forwarded.split(",", 1)[0].strip()
        if first:
            return first
    return get_remote_address(request)


# Shared Limiter instance for SlowAPI route rate limiting
limiter = Limiter(
    key_func=client_address,
    default_limits=["60/minute"],
    storage_uri=settings.REDIS_URL or "memory://",
)
