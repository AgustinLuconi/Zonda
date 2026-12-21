from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="ZONDA_", extra="ignore")

    database_url: str = "postgresql+psycopg://zonda:zonda@localhost:5432/zonda"

    # Motor de tiempos y distancias: "haversine" (aproximado, sin dependencias) u "osrm".
    matrix_provider: Literal["haversine", "osrm"] = "haversine"
    osrm_url: str = "http://localhost:5000"

    # Optimizador: "greedy" (simple, para desarrollo) o "vroom".
    optimizer: Literal["greedy", "vroom"] = "greedy"
    vroom_url: str = "http://localhost:3000"

    cors_origins: list[str] = ["http://localhost:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
