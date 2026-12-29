"""Signs and verifies user tokens. The only module that knows which algorithm is in force.

Private mode uses ES256, so that the business API can verify a token without being able to create
one. The other modes have a single service and keep HS256 with SECRET_KEY.
See docs/private-platform/TOKEN_SIGNING.md.
"""
import jwt

from app.core.config import get_settings
from app.core.signing_key import load_private_key

settings = get_settings()

PRIVATE_ALGORITHM = "ES256"
ISSUER = "documind"
AUDIENCE = "documind-api"


def encode(claims: dict) -> str:
    if settings.is_private:
        return jwt.encode({**claims, "iss": ISSUER, "aud": AUDIENCE}, load_private_key(settings.JWT_PRIVATE_KEY),
                          algorithm=PRIVATE_ALGORITHM)
    return jwt.encode(claims, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode(token: str) -> dict:
    """Return the claims, or raise jwt.InvalidTokenError. The caller checks the token type."""
    if settings.is_private:
        return jwt.decode(token, load_private_key(settings.JWT_PRIVATE_KEY).public_key(),
                          algorithms=[PRIVATE_ALGORITHM], issuer=ISSUER, audience=AUDIENCE,
                          options={"require": ["iss", "aud", "sub", "exp"]})
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
