from jwt import InvalidTokenError
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core import tokens
from app.core.config import get_settings

settings = get_settings()


def exempt_non_demo_request(request) -> bool:
    """Only valid public-demo JWTs consume the strict per-IP AI budget."""
    authorization = request.headers.get("authorization", "")
    if not authorization.lower().startswith("bearer "):
        return True
    try:
        payload = tokens.decode(authorization.split(" ", 1)[1])
    except (InvalidTokenError, IndexError):
        return True
    return not bool(payload.get("is_demo"))


def demo_question_limit() -> str:
    """Ten an hour protects a paid model. Quoting costs a few milliseconds, so the demo without a model allows more."""
    return "60/hour" if settings.local_excerpts else "10/hour"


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
