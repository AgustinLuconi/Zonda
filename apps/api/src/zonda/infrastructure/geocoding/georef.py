"""Adaptador para Georef, el servicio de normalización de direcciones del Estado argentino.

Documentación: https://www.argentina.gob.ar/georef/normalizacion-de-direcciones
Usa la consulta por lotes (POST /direcciones), que acepta hasta 1000 direcciones por pedido.
Las coordenadas que devuelve son aproximadas: por eso el panel deja corregirlas en el mapa.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import httpx

from zonda.domain.geocoding import GeocodeQuery, GeocodeResult, GeocodingError
from zonda.domain.models import Location

BATCH_SIZE = 1000


class GeorefGeocoder:
    name = "georef"

    def __init__(
        self,
        base_url: str,
        default_province: str | None = None,
        timeout_s: float = 30.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._url = base_url.rstrip("/") + "/direcciones"
        self._default_province = default_province
        self._client = client or httpx.Client(timeout=timeout_s)

    def _payload(self, query: GeocodeQuery) -> dict[str, Any]:
        item: dict[str, Any] = {"direccion": query.address, "max": 1}
        province = query.province or self._default_province
        if province:
            item["provincia"] = province
        return item

    def geocode_many(self, queries: Sequence[GeocodeQuery]) -> list[GeocodeResult | None]:
        results: list[GeocodeResult | None] = []
        for start in range(0, len(queries), BATCH_SIZE):
            chunk = queries[start : start + BATCH_SIZE]
            body = {"direcciones": [self._payload(q) for q in chunk]}
            try:
                response = self._client.post(self._url, json=body)
                response.raise_for_status()
                data = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                raise GeocodingError(f"No se pudo consultar Georef: {exc}") from exc
            results.extend(parse_batch(data, expected=len(chunk)))
        return results


def parse_batch(data: dict[str, Any], expected: int) -> list[GeocodeResult | None]:
    raw = data.get("resultados")
    if not isinstance(raw, list) or len(raw) != expected:
        raise GeocodingError("Georef devolvió una respuesta inesperada")
    return [_first_match(item) for item in raw]


def _first_match(item: dict[str, Any]) -> GeocodeResult | None:
    for direccion in item.get("direcciones") or []:
        ubicacion = direccion.get("ubicacion") or {}
        lat, lon = ubicacion.get("lat"), ubicacion.get("lon")
        if lat is None or lon is None:
            continue
        return GeocodeResult(
            location=Location(lat=float(lat), lon=float(lon)),
            normalized_address=str(direccion.get("nomenclatura") or ""),
        )
    return None


class DisabledGeocoder:
    """Para instalaciones sin geocodificación: nunca encuentra nada."""

    name = "none"

    def geocode_many(self, queries: Sequence[GeocodeQuery]) -> list[GeocodeResult | None]:
        return [None] * len(queries)
