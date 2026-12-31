"""
Auth API Routes
POST /api/v1/auth/register  — create account
POST /api/v1/auth/login     — get tokens
POST /api/v1/auth/refresh   — rotate access token
GET  /api/v1/auth/me        — get current user profile
"""
import hashlib
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer

from app.core.config import get_settings
from app.core.limiter import limiter
from app.core.logging import get_logger
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    verify_password,
)
from app.db.database import get_db, get_system_db
from app.models.models import RefreshSession, User
from app.schemas.schemas import (
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserPublic,
)
from app.services import audit
from app.services.demo_service import DEMO_EMAIL

router = APIRouter(prefix="/auth", tags=["Authentication"])
logger = get_logger(__name__)


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def start_refresh_session(user_id, db: AsyncSession) -> str:
    sid = str(uuid4())
    token = create_refresh_token(str(user_id), extra={"sid": sid})
    expiry = datetime.fromtimestamp(decode_token(token)["exp"], tz=timezone.utc)
    await db.execute(delete(RefreshSession).where(RefreshSession.expires_at < datetime.now(timezone.utc)))
    db.add(RefreshSession(id=sid, user_id=user_id, token_digest=digest(token), expires_at=expiry))
    await db.commit()
    return token


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def register(request: Request, payload: RegisterRequest, db: AsyncSession = Depends(get_system_db)):
    """Create a new user account."""
    # Check uniqueness
    result = await db.execute(select(User).where(User.email == payload.email))
    if payload.email.casefold() == DEMO_EMAIL or result.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
    )
    db.add(user)
    await db.flush()  # Get the generated ID before commit

    access_token = create_access_token(str(user.id), extra={"role": user.role.value})
    await audit.record(db, "auth.register", actor=user.id)
    refresh_token = await start_refresh_session(user.id, db)

    logger.info("user_registered", user_id=str(user.id))
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=get_settings().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/login", response_model=TokenResponse)
@limiter.limit("10/minute")
async def login(request: Request, payload: LoginRequest, db: AsyncSession = Depends(get_system_db)):
    """Authenticate and receive JWT tokens."""
    result = await db.execute(select(User).where(User.email == payload.email))
    user = result.scalar_one_or_none()

    # Constant-time comparison — don't short-circuit on "user not found"
    if not user or user.email.casefold() == DEMO_EMAIL or not verify_password(payload.password, user.hashed_password):
        await audit.record_login_failure(user.id if user else None, "invalid_credentials")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        await audit.record_login_failure(user.id, "account_deactivated")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Contact support.",
        )

    access_token = create_access_token(str(user.id), extra={"role": user.role.value})
    await audit.record(db, "auth.login", actor=user.id)
    refresh_token = await start_refresh_session(user.id, db)

    logger.info("user_logged_in", user_id=str(user.id))
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=get_settings().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/demo", response_model=TokenResponse)
@limiter.limit("30/minute")  # Every page load of /demo counts, and an office shares one address. Questions have their own limit.
async def login_demo(request: Request, db: AsyncSession = Depends(get_db)):
    """
    Instant public demo access — zero friction, pre-seeded with sample documents.
    Allows recruiters, hiring managers, and portfolio visitors to experience DocuMind
    immediately without registration walls.
    """
    if get_settings().is_private:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Demo access is not available")
    from app.services.demo_service import ensure_demo_user
    user = await ensure_demo_user(db)
    access_token = create_access_token(
        str(user.id),
        extra={"role": user.role.value, "is_demo": True},
        expires_delta=timedelta(hours=2),
    )
    refresh_token = create_refresh_token(
        str(user.id),
        extra={"role": user.role.value, "is_demo": True},
        expires_delta=timedelta(hours=2),
    )
    logger.info("demo_session_created", user_id=str(user.id))
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=60 * 60 * 2,  # 2 hours
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(payload: RefreshRequest, db: AsyncSession = Depends(get_system_db)):
    """Exchange a refresh token for a new access token."""
    token_data = decode_token(payload.refresh_token)
    if token_data.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    from uuid import UUID
    result = await db.execute(select(User).where(User.id == UUID(token_data["sub"])))
    user = result.scalar_one_or_none()
    if user is None and token_data.get("is_demo") and not get_settings().is_private:
        from app.services.demo_service import DEMO_USER_ID, ensure_demo_user

        if UUID(token_data["sub"]) == DEMO_USER_ID:
            user = await ensure_demo_user(db)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    is_demo = user.email.casefold() == DEMO_EMAIL or bool(token_data.get("is_demo"))
    token_lifetime = timedelta(hours=2) if is_demo else None
    token_extra = {"role": user.role.value, **({"is_demo": True} if is_demo else {})}
    access_token = create_access_token(
        str(user.id), extra=token_extra, expires_delta=token_lifetime
    )
    new_refresh = create_refresh_token(
        str(user.id), extra={**token_extra, "sid": token_data.get("sid"), "jti": str(uuid4())}, expires_delta=token_lifetime
    )
    # Public demo instances have independent, ephemeral databases.
    if not is_demo:
        expiry = datetime.fromtimestamp(decode_token(new_refresh)["exp"], tz=timezone.utc)
        rotated = await db.scalar(update(RefreshSession).where(
            RefreshSession.id == token_data.get("sid"),
            RefreshSession.user_id == user.id,
            RefreshSession.expires_at > datetime.now(timezone.utc),
            RefreshSession.token_digest == digest(payload.refresh_token),
        ).values(token_digest=digest(new_refresh), expires_at=expiry)
          .returning(RefreshSession.id).execution_options(synchronize_session=False))
        if not rotated:
            raise HTTPException(status_code=401, detail="Refresh session has ended")
        await db.commit()

    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh,
        expires_in=60 * 60 * 2 if is_demo else get_settings().ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout", status_code=204)
async def logout(payload: RefreshRequest, db: AsyncSession = Depends(get_system_db)):
    claims = decode_token(payload.refresh_token)
    if claims.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    if claims.get("is_demo"):
        return
    from uuid import UUID
    await db.execute(delete(RefreshSession).where(
        RefreshSession.id == claims.get("sid"), RefreshSession.user_id == UUID(claims["sub"])
    ))
    await db.commit()


@router.get("/me", response_model=UserPublic)
async def get_me(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get the authenticated user's profile."""
    from uuid import UUID
    result = await db.execute(
        select(User).options(defer(User.hashed_password)).where(User.id == UUID(current_user["sub"]))
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    profile = UserPublic.model_validate(user)
    profile.is_demo = bool(current_user.get("is_demo"))
    return profile
