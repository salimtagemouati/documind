"""Private mode: accept requests only from the business API.

The internal token proves which service is calling and for whom. It grants no access: the user's
bearer token and the document permissions are still checked by the routes.
"""
import re
from contextvars import ContextVar
from urllib.parse import parse_qs
from uuid import uuid4

import jwt
import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.logging import get_logger

settings = get_settings()
logger = get_logger(__name__)

ISSUER = "documind-business-api"
AUDIENCE = "documind-ai-service"
ANONYMOUS = "anonymous"
MAX_LIFETIME_SECONDS = 60
CLOCK_SKEW_SECONDS = 5
OPEN_PATHS = {"/health", "/ready"}
AUTH_PREFIX = "/api/v1/auth/"
_CORRELATION_ID = re.compile(r"[A-Za-z0-9-]{8,64}")

correlation_id: ContextVar[str | None] = ContextVar("correlation_id", default=None)


class InvalidInternalToken(Exception):
    """The caller is not the business API, or it is acting for somebody else."""


def verify_internal_token(token: str) -> dict:
    try:
        claims = jwt.decode(
            token, settings.INTERNAL_SERVICE_KEY, algorithms=["HS256"], issuer=ISSUER, audience=AUDIENCE,
            leeway=CLOCK_SKEW_SECONDS, options={"require": ["iss", "aud", "sub", "cid", "iat", "exp"]},
        )
    except jwt.InvalidTokenError as exc:
        raise InvalidInternalToken(type(exc).__name__) from None
    if not 0 < claims["exp"] - claims["iat"] <= MAX_LIFETIME_SECONDS:
        raise InvalidInternalToken("lifetime")
    if not isinstance(claims["cid"], str) or not _CORRELATION_ID.fullmatch(claims["cid"]):
        raise InvalidInternalToken("cid")
    return claims


def _single(headers: Headers, name: str) -> str:
    """A repeated header could be read differently here and by a route, so it is refused."""
    values = headers.getlist(name)
    if len(values) > 1:
        raise InvalidInternalToken(f"repeated {name}")
    return values[0] if values else ""


def _bearer_subject(token: str) -> str:
    """Subject of a valid user access token. Anything else is anonymous and the route will refuse it."""
    try:
        claims = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except jwt.InvalidTokenError:
        return ANONYMOUS
    subject = claims.get("sub")
    return subject if subject and claims.get("type") == "access" else ANONYMOUS


def authenticate(scope: Scope) -> str:
    """Check the internal token against the user token of the same request. Returns the correlation ID."""
    headers = Headers(scope=scope)
    token = _single(headers, "x-internal-token")
    if not token:
        raise InvalidInternalToken("missing")
    claims = verify_internal_token(token)

    if scope["type"] == "websocket":
        tokens = parse_qs(scope.get("query_string", b"").decode("latin-1")).get("token", [])
        if len(tokens) > 1:
            raise InvalidInternalToken("repeated token")
        user_token = tokens[0] if tokens else ""
    else:
        scheme, _, user_token = _single(headers, "authorization").partition(" ")
        if scheme.lower() != "bearer":
            user_token = ""
    # Signing in, refreshing and signing out are proxied as anonymous whatever the browser sent along.
    anonymous_route = claims["sub"] == ANONYMOUS and scope["path"].startswith(AUTH_PREFIX)
    if not anonymous_route and claims["sub"] != _bearer_subject(user_token.strip()):
        raise InvalidInternalToken("subject")
    return claims["cid"]


class InternalAuthMiddleware:
    """Outermost ASGI layer, so it covers every route, including unknown ones and WebSockets."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if not settings.is_private or scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        # Without a verified token the caller's correlation ID is not trusted.
        cid = str(uuid4())
        refused = None
        if scope["type"] == "websocket" or scope["path"] not in OPEN_PATHS:
            try:
                cid = authenticate(scope)
            except InvalidInternalToken as exc:
                refused = str(exc)

        reset = correlation_id.set(cid)
        try:
            with structlog.contextvars.bound_contextvars(correlation_id=cid):
                if refused is not None:
                    logger.warning("internal_token_refused", reason=refused, transport=scope["type"])
                    if scope["type"] == "websocket":
                        await send({"type": "websocket.close", "code": 1008, "reason": "Unauthorized"})
                        return
                    response = JSONResponse({"detail": "Unauthorized"}, status_code=401,
                                            headers={"X-Correlation-ID": cid})
                    await response(scope, receive, send)
                    return

                async def send_with_id(message: Message) -> None:
                    if message["type"] in ("http.response.start", "websocket.accept"):
                        MutableHeaders(scope=message)["X-Correlation-ID"] = cid
                    await send(message)

                await self.app(scope, receive, send_with_id)
        finally:
            correlation_id.reset(reset)
