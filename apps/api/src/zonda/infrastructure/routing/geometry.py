"""Geometría de las rutas para el mapa.

Con OSRM se pide el recorrido real por calles. Sin OSRM no hay geometría y el mapa une las
paradas en línea recta. Si OSRM falla, el plan se guarda igual, sin geometría: es un dibujo,
no algo de lo que dependa el reparto.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence

import httpx

from zonda.domain.models import Location

logger = logging.getLogger(__name__)


class NoGeometry:
    name = "none"

    def geometry(self, points: Sequence[Location]) -> list[tuple[float, float]] | None:
        return None


class OsrmGeometryProvider:
    name = "osrm"

    def __init__(self, base_url: str, profile: str = "driving", timeout_s: float = 30.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._profile = profile
        self._timeout = timeout_s

    def geometry(self, points: Sequence[Location]) -> list[tuple[float, float]] | None:
        if len(points) < 2:
            return None
        coords = ";".join(f"{p.lon:.6f},{p.lat:.6f}" for p in points)
        url = f"{self._base_url}/route/v1/{self._profile}/{coords}"
        try:
            response = httpx.get(
                url,
                params={"overview": "full", "geometries": "geojson", "steps": "false"},
                timeout=self._timeout,
            )
            response.raise_for_status()
            return parse_osrm_route(response.json())
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("No se pudo pedir la geometría a OSRM: %s", exc)
            return None


def parse_osrm_route(body: dict[str, object]) -> list[tuple[float, float]]:
    if body.get("code") != "Ok":
        raise ValueError(f"OSRM respondió {body.get('code')}: {body.get('message')}")
    routes = body.get("routes")
    if not isinstance(routes, list) or not routes:
        raise ValueError("OSRM no devolvió ninguna ruta")
    geometry = routes[0].get("geometry") if isinstance(routes[0], dict) else None
    coordinates = geometry.get("coordinates") if isinstance(geometry, dict) else None
    if not isinstance(coordinates, list) or len(coordinates) < 2:
        raise ValueError("OSRM devolvió una ruta sin geometría")
    return [(float(lon), float(lat)) for lon, lat in coordinates]
