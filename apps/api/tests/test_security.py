from datetime import UTC, datetime, timedelta

import pytest
from pydantic import SecretStr, ValidationError

from zonda.config import Settings
from zonda.infrastructure.security import (
    InvalidTokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)

SETTINGS = Settings(jwt_secret=SecretStr("x" * 40), access_token_minutes=30)


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("una-clave-larga")
    assert hashed.startswith("$argon2")
    assert verify_password("una-clave-larga", hashed)
    assert not verify_password("otra-clave-larga", hashed)


def test_token_roundtrip() -> None:
    token = create_access_token(SETTINGS, "user-123")
    assert token.expires_in == 30 * 60
    assert decode_access_token(SETTINGS, token.token) == "user-123"


def test_expired_token_is_rejected() -> None:
    old = datetime.now(UTC) - timedelta(hours=2)
    token = create_access_token(SETTINGS, "user-123", now=old)
    with pytest.raises(InvalidTokenError):
        decode_access_token(SETTINGS, token.token)


def test_token_signed_with_other_secret_is_rejected() -> None:
    other = Settings(jwt_secret=SecretStr("y" * 40))
    token = create_access_token(other, "user-123")
    with pytest.raises(InvalidTokenError):
        decode_access_token(SETTINGS, token.token)


def test_garbage_token_is_rejected() -> None:
    with pytest.raises(InvalidTokenError):
        decode_access_token(SETTINGS, "no-es-un-token")


def test_production_requires_a_real_secret() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production")
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret=SecretStr("corta"))
    prod_db = "postgresql+psycopg://zonda:una-clave-larga@db:5432/zonda"
    assert Settings(environment="production", jwt_secret=SecretStr("z" * 40), database_url=prod_db)


def test_production_rejects_the_development_database_password() -> None:
    with pytest.raises(ValidationError, match="clave de desarrollo"):
        Settings(environment="production", jwt_secret=SecretStr("z" * 40))
