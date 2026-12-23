from __future__ import annotations

from datetime import date, datetime
from functools import lru_cache
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "solo-para-desarrollo-cambiar-en-produccion"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="ZONDA_", extra="ignore")

    database_url: str = "postgresql+psycopg://zonda:zonda@localhost:5432/zonda"

    # Motor de tiempos y distancias: "haversine" (aproximado, sin dependencias) u "osrm".
    matrix_provider: Literal["haversine", "osrm"] = "haversine"
    osrm_url: str = "http://localhost:5000"

    # Optimizador: "greedy" (simple, para desarrollo) o "vroom".
    optimizer: Literal["greedy", "vroom"] = "greedy"
    vroom_url: str = "http://localhost:3000"

    # Geocodificación de direcciones: "georef" (Estado argentino, gratis) o "none".
    geocoder: Literal["georef", "none"] = "georef"
    georef_url: str = "https://apis.datos.gob.ar/georef/api/v2.0"
    # Provincia que se usa cuando la dirección no la dice. Vacío para buscar en todo el país.
    default_province: str | None = "Mendoza"

    # Carpeta donde se guardan las fotos y firmas de las entregas.
    media_dir: str = "media"
    # Tamaño máximo de una foto de entrega, en MB.
    max_photo_mb: int = 8

    # Zona horaria para saber qué día es "hoy" al armar un plan.
    timezone: str = "America/Argentina/Mendoza"

    cors_origins: list[str] = ["http://localhost:5173"]

    environment: Literal["development", "test", "production"] = "development"

    # Autenticación con JWT. En producción la clave es obligatoria y tiene que ser larga.
    jwt_secret: SecretStr = SecretStr(DEV_JWT_SECRET)
    jwt_algorithm: Literal["HS256"] = "HS256"
    access_token_minutes: int = 60

    # Después de tantos logins fallidos seguidos (por email o por IP), se bloquea un rato.
    login_max_failures: int = 5
    login_lockout_minutes: int = 15

    @model_validator(mode="after")
    def _check_production_secret(self) -> Settings:
        secret = self.jwt_secret.get_secret_value()
        if self.environment == "production" and (secret == DEV_JWT_SECRET or len(secret) < 32):
            raise ValueError(
                "En producción ZONDA_JWT_SECRET tiene que tener al menos 32 caracteres"
            )
        if self.environment == "production" and ":zonda@" in self.database_url:
            raise ValueError("En producción la base de datos no puede usar la clave de desarrollo")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


def today(settings: Settings) -> date:
    """El día de hoy en la zona horaria del reparto."""
    return datetime.now(ZoneInfo(settings.timezone)).date()
