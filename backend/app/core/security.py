"""
Authentication layer — JWT creation, verification, and FastAPI dependencies.
Supports access tokens (short-lived) and refresh tokens (long-lived).
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db import database
from app.db.database import get_db
from app.models.models import User

settings = get_settings()

# ─── Password hashing ────────────────────────────────────────────────────────
bearer_scheme = HTTPBearer()


def hash_password(password: str) -> str:
    """Hash password using bcrypt (truncating to 72 bytes per bcrypt standard)."""
    pwd_bytes = password.encode("utf-8")[:72]
    return bcrypt.hashpw(pwd_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Verify password using bcrypt."""
    try:
        pwd_bytes = plain.encode("utf-8")[:72]
        return bcrypt.checkpw(pwd_bytes, hashed.encode("utf-8"))
    except Exception:
        return False


# ─── Token creation ──────────────────────────────────────────────────────────
def create_access_token(
    subject: str,
    extra: dict = None,
    expires_delta: timedelta = None,
) -> str:
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(
            minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
        )
    payload = {
        "sub": subject,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "access",
        **(extra or {}),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(
    subject: str,
    extra: dict = None,
    expires_delta: timedelta = None,
) -> str:
    expire = datetime.now(timezone.utc) + (
        expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    )
    payload = {
        "sub": subject,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
        "type": "refresh",
        **(extra or {}),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
        UUID(payload["sub"])
        if not payload.get("exp"):
            raise ValueError("Missing expiration")
        return payload
    except (InvalidTokenError, ValueError, KeyError, TypeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalid or expired",
            headers={"WWW-Authenticate": "Bearer"},
        )


async def load_identity(db: AsyncSession, user_id: UUID):
    """The columns needed to authorize a request; the request role cannot read password hashes."""
    return (await db.execute(
        select(User.id, User.email, User.role, User.is_active).where(User.id == user_id)
    )).one_or_none()


# ─── FastAPI dependency — inject current user ────────────────────────────────
async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Dependency: validates Bearer token and returns the decoded payload.
    Use in route handlers: current_user: dict = Depends(get_current_user)
    """
    payload = decode_token(credentials.credentials)
    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Expected access token",
        )
    user_id = UUID(payload["sub"])
    await database.bind_user(db, user_id)
    user = await load_identity(db, user_id)
    if user is None and payload.get("is_demo") and not settings.is_private:
        from app.services.demo_service import DEMO_USER_ID, ensure_demo_user

        if UUID(payload["sub"]) == DEMO_USER_ID:
            # A fresh stateless instance has not seeded the demo yet; recreate it identically.
            user = await ensure_demo_user(db)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account unavailable")
    # Database identity is authoritative, including tokens issued before demo isolation.
    payload["role"] = user.role.value
    payload["is_demo"] = bool(payload.get("is_demo")) or user.email.casefold() == "demo@documind.app"
    return payload


def ensure_not_demo(current_user: dict) -> None:
    """Reject state-changing operations for public demo sessions."""
    if current_user.get("is_demo"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo accounts are read-only. Create a free account to continue.",
        )


async def get_current_admin(
    current_user: dict = Depends(get_current_user),
) -> dict:
    """Dependency: ensures the authenticated user has admin role."""
    if current_user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )
    return current_user
