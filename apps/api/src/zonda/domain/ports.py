"""Puertos del dominio: lo que la aplicación necesita del mundo exterior.

Cada motor (OSRM, openrouteservice, Mapbox, VROOM, OR-Tools...) se conecta con un adaptador
que implementa uno de estos protocolos, así se puede cambiar sin tocar el resto.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from zonda.domain.models import Location, Plan, RoutingProblem, TravelMatrix


class TravelMatrixProvider(Protocol):
    """Calcula tiempos y distancias de viaje entre puntos."""

    name: str

    def matrix(self, locations: Sequence[Location]) -> TravelMatrix: ...


class RouteOptimizer(Protocol):
    """Reparte los envíos entre los vehículos y ordena las paradas."""

    name: str

    def optimize(self, problem: RoutingProblem, matrix: TravelMatrix) -> Plan: ...


class RoutingError(RuntimeError):
    """Falló el motor de ruteo u optimización."""


class RouteGeometryProvider(Protocol):
    """Dibuja el recorrido por calles que une puntos en orden, para mostrarlo en el mapa."""

    name: str

    def geometry(self, points: Sequence[Location]) -> list[tuple[float, float]] | None:
        """Coordenadas (lon, lat) del recorrido, o None si no hay geometría por calles."""
        ...
