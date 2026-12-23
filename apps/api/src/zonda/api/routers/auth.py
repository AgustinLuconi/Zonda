from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from zonda.api.auth import CurrentUser, user_from_row
from zonda.api.schemas import TokenOut, UserOut
from zonda.config import Settings, get_settings
from zonda.infrastructure.db.models import UserRow
from zonda.infrastructure.db.session import get_session
from zonda.infrastructure.rate_limit import LoginLimiter, TooManyAttemptsError
from zonda.infrastructure.security import DUMMY_HASH, create_access_token, verify_password

router = APIRouter(prefix="/auth", tags=["autenticación"])


@lru_cache
def get_login_limiter() -> LoginLimiter:
    settings = get_settings()
    return LoginLimiter(settings.login_max_failures, settings.login_lockout_minutes * 60)


@router.post("/login", response_model=TokenOut)
def login(
    request: Request,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
    limiter: Annotated[LoginLimiter, Depends(get_login_limiter)],
) -> TokenOut:
    """Login con email (en el campo ``username``) y contraseña. Devuelve un token Bearer.

    Después de varios intentos fallidos seguidos, con el mismo email o desde la misma IP, responde
    429 por un rato.
    """
    email = form.username.strip().lower()
    keys = (f"email:{email}", f"ip:{request.client.host if request.client else '?'}")
    try:
        limiter.check(*keys)
    except TooManyAttemptsError as exc:
        minutes = max(1, round(exc.retry_after / 60))
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Demasiados intentos fallidos. Probá de nuevo en {minutes} minutos.",
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
    row = session.scalars(select(UserRow).where(UserRow.email == email)).first()
    password_ok = verify_password(form.password, row.password_hash if row else DUMMY_HASH)
    if row is None or not password_ok or not row.is_active:
        limiter.failed(*keys)
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Email o contraseña incorrectos",
            headers={"WWW-Authenticate": "Bearer"},
        )
    limiter.succeeded(keys[0])
    row.last_login_at = datetime.now(UTC)
    session.commit()
    token = create_access_token(settings, str(row.id))
    return TokenOut(
        access_token=token.token,
        expires_in=token.expires_in,
        user=UserOut.from_user(user_from_row(row), is_active=True),
    )


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser) -> UserOut:
    return UserOut.from_user(user, is_active=True)
