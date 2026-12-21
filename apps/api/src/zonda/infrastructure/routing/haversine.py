"""Matriz aproximada por distancia en línea recta.

Sirve para desarrollar sin OSRM y para los tests. Multiplica la distancia en línea recta por un
factor de desvío (las calles no van en línea recta) y usa una velocidad media urbana.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from zonda.domain.models import Location, TravelMatrix

EARTH_RADIUS_M = 6_371_000


def haversine_m(a: Location, b: Location) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (a.lat, a.lon, b.lat, b.lon))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


class HaversineMatrixProvider:
    name = "haversine"

    def __init__(self, speed_kmh: float = 25.0, detour_factor: float = 1.3) -> None:
        if speed_kmh <= 0 or detour_factor < 1:
            raise ValueError("Velocidad o factor de desvío inválidos")
        self._speed_ms = speed_kmh * 1000 / 3600
        self._detour = detour_factor

    def matrix(self, locations: Sequence[Location]) -> TravelMatrix:
        distances: list[tuple[int, ...]] = []
        durations: list[tuple[int, ...]] = []
        for a in locations:
            row_dist = [round(haversine_m(a, b) * self._detour) for b in locations]
            distances.append(tuple(row_dist))
            durations.append(tuple(round(d / self._speed_ms) for d in row_dist))
        return TravelMatrix(durations=tuple(durations), distances=tuple(distances))
