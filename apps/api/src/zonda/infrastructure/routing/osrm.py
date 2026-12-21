"""Adaptador para OSRM (Open Source Routing Machine), usando el servicio /table."""

from __future__ import annotations

from collections.abc import Sequence

import httpx

from zonda.domain.models import Location, TravelMatrix
from zonda.domain.ports import RoutingError


class OsrmMatrixProvider:
    name = "osrm"

    def __init__(self, base_url: str, profile: str = "driving", timeout_s: float = 30.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._profile = profile
        self._timeout = timeout_s

    def _url(self, locations: Sequence[Location]) -> str:
        coords = ";".join(f"{loc.lon:.6f},{loc.lat:.6f}" for loc in locations)
        return f"{self._base_url}/table/v1/{self._profile}/{coords}"

    def matrix(self, locations: Sequence[Location]) -> TravelMatrix:
        if not locations:
            return TravelMatrix(durations=(), distances=())
        try:
            response = httpx.get(
                self._url(locations),
                params={"annotations": "duration,distance"},
                timeout=self._timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise RoutingError(f"No se pudo consultar OSRM: {exc}") from exc
        return parse_osrm_table(response.json())


def parse_osrm_table(body: dict[str, object]) -> TravelMatrix:
    if body.get("code") != "Ok":
        raise RoutingError(f"OSRM respondió con error: {body.get('code')} {body.get('message')}")
    raw_durations = body.get("durations")
    raw_distances = body.get("distances")
    if not isinstance(raw_durations, list) or not isinstance(raw_distances, list):
        raise RoutingError("OSRM no devolvió duraciones y distancias")

    def to_ints(rows: list[list[float | None]], what: str) -> tuple[tuple[int, ...], ...]:
        result = []
        for row in rows:
            if any(v is None for v in row):
                raise RoutingError(f"OSRM no encontró camino entre algunos puntos ({what})")
            result.append(tuple(round(float(v)) for v in row if v is not None))
        return tuple(result)

    return TravelMatrix(
        durations=to_ints(raw_durations, "duraciones"),
        distances=to_ints(raw_distances, "distancias"),
    )
