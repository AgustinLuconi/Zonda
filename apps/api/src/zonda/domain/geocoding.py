"""Geocodificación: pasar de una dirección escrita a coordenadas."""

from __future__ import annotations

import enum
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


class MatchStatus(enum.StrEnum):
    FOUND = "found"
    NOT_FOUND = "not_found"
    AMBIGUOUS = "ambiguous"
    """Hay varias calles que coinciden en lugares distintos y no se puede elegir una."""
    NEEDS_AREA = "needs_area"
    """La dirección no dice en qué departamento o localidad está, y sin eso no es confiable."""
    NO_POSITION = "no_position"
    """La calle existe, pero el servicio no tiene ubicada esa altura."""


@dataclass(frozen=True, slots=True)
class GeocodeMatch:
    status: MatchStatus
    result: GeocodeResult | None = None

    @classmethod
    def found(cls, result: GeocodeResult) -> GeocodeMatch:
        return cls(MatchStatus.FOUND, result)

    @classmethod
    def not_found(cls) -> GeocodeMatch:
        return cls(MatchStatus.NOT_FOUND)

    @classmethod
    def ambiguous(cls) -> GeocodeMatch:
        return cls(MatchStatus.AMBIGUOUS)

    @classmethod
    def needs_area(cls) -> GeocodeMatch:
        return cls(MatchStatus.NEEDS_AREA)

    @classmethod
    def no_position(cls) -> GeocodeMatch:
        return cls(MatchStatus.NO_POSITION)


class Geocoder(Protocol):
    name: str

    def geocode_many(self, queries: Sequence[GeocodeQuery]) -> list[GeocodeMatch]:
        """Un resultado por consulta, en el mismo orden."""
        ...


class GeocodingError(RuntimeError):
    """Falló el servicio de geocodificación (no es lo mismo que no encontrar una dirección)."""
