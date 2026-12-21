"""Geocodificación: pasar de una dirección escrita a coordenadas."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from zonda.domain.models import Location


@dataclass(frozen=True, slots=True)
class GeocodeQuery:
    address: str
    province: str | None = None


@dataclass(frozen=True, slots=True)
class GeocodeResult:
    location: Location
    normalized_address: str


class Geocoder(Protocol):
    name: str

    def geocode_many(self, queries: Sequence[GeocodeQuery]) -> list[GeocodeResult | None]:
        """Un resultado por consulta, en el mismo orden. ``None`` si no se encontró."""
        ...


class GeocodingError(RuntimeError):
    """Falló el servicio de geocodificación (no es lo mismo que no encontrar una dirección)."""
