"""P-256 keys for user tokens in private mode, as single-line base64.

Imports no settings, so scripts can create a key before the application is configured.
"""
import base64
import binascii
from functools import lru_cache

from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
    PublicFormat,
    load_der_private_key,
)


def generate_private_key() -> str:
    der = ec.generate_private_key(ec.SECP256R1()).private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())
    return base64.b64encode(der).decode()


@lru_cache(maxsize=4)
def load_private_key(text: str) -> ec.EllipticCurvePrivateKey:
    """Raises ValueError with a message that never repeats the key."""
    try:
        key = load_der_private_key(base64.b64decode(text, validate=True), password=None)
    except (binascii.Error, ValueError, TypeError):
        raise ValueError("JWT_PRIVATE_KEY is not a base64 PKCS#8 key") from None
    if not isinstance(key, ec.EllipticCurvePrivateKey) or not isinstance(key.curve, ec.SECP256R1):
        raise ValueError("JWT_PRIVATE_KEY must be a P-256 key")
    return key


def public_key_text(private_key: str) -> str:
    """What the business API needs as JWT_PUBLIC_KEY."""
    der = load_private_key(private_key).public_key().public_bytes(Encoding.DER, PublicFormat.SubjectPublicKeyInfo)
    return base64.b64encode(der).decode()
