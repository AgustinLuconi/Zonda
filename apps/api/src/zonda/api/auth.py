"""Dependencias de autenticación y permisos por rol."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from zonda.config import Settings, get_settings
from zonda.domain.users import AuthenticatedUser, Role
from zonda.infrastructure.db.models import UserRow
from zonda.infrastructure.db.session import get_session
from zonda.infrastructure.security import InvalidTokenError, decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login", auto_error=False)

_UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Sesión inválida o vencida",
    headers={"WWW-Authenticate": "Bearer"},
)


def user_from_row(row: UserRow) -> AuthenticatedUser:
    return AuthenticatedUser(
        id=str(row.id), email=row.email, full_name=row.full_name, role=row.role
    )


def get_current_user(
    token: Annotated[str | None, Depends(oauth2_scheme)],
    session: Annotated[Session, Depends(get_session)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthenticatedUser:
    if not token:
        raise _UNAUTHORIZED
    try:
        user_id = uuid.UUID(decode_access_token(settings, token))
    except (InvalidTokenError, ValueError) as exc:
        raise _UNAUTHORIZED from exc
    # El rol y el estado se leen de la base en cada pedido: si un admin desactiva a alguien
    # o le cambia el rol, el cambio vale de inmediato aunque su token siga vigente.
    row = session.get(UserRow, user_id)
    if row is None or not row.is_active:
        raise _UNAUTHORIZED
    return user_from_row(row)


CurrentUser = Annotated[AuthenticatedUser, Depends(get_current_user)]


def require_roles(*roles: Role) -> Callable[[AuthenticatedUser], AuthenticatedUser]:
    allowed = frozenset(roles)

    def checker(user: CurrentUser) -> AuthenticatedUser:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No tenés permiso para esta acción")
        return user

    return checker


AdminOnly = Depends(require_roles(Role.ADMIN))
Staff = Depends(require_roles(Role.ADMIN, Role.DISPATCHER))
