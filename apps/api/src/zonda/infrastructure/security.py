"""Contraseñas (Argon2) y tokens de acceso (JWT)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
from pwdlib import PasswordHash

from zonda.config import Settings

_hasher = PasswordHash.recommended()

# Hash de una contraseña cualquiera: se verifica contra él cuando el usuario no existe,
# así el login tarda lo mismo y no revela qué emails están registrados.
DUMMY_HASH = _hasher.hash("zonda-usuario-inexistente")

MIN_PASSWORD_LENGTH = 10


class InvalidTokenError(Exception):
    """El token falta, está vencido o no es válido."""


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return _hasher.verify(password, password_hash)


@dataclass(frozen=True, slots=True)
class AccessToken:
    token: str
    expires_in: int


def create_access_token(
    settings: Settings, user_id: str, now: datetime | None = None
) -> AccessToken:
    issued = now or datetime.now(UTC)
    lifetime = timedelta(minutes=settings.access_token_minutes)
    payload = {"sub": user_id, "iat": issued, "exp": issued + lifetime, "type": "access"}
    token = jwt.encode(
        payload, settings.jwt_secret.get_secret_value(), algorithm=settings.jwt_algorithm
    )
    return AccessToken(token=token, expires_in=int(lifetime.total_seconds()))


def decode_access_token(settings: Settings, token: str) -> str:
    """Devuelve el id del usuario del token, o lanza ``InvalidTokenError``."""
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            options={"require": ["sub", "exp", "iat"]},
        )
    except jwt.PyJWTError as exc:
        raise InvalidTokenError(str(exc)) from exc
    if payload.get("type") != "access" or not isinstance(payload.get("sub"), str):
        raise InvalidTokenError("Tipo de token inválido")
    return str(payload["sub"])
