"""Adaptador para Georef, el servicio de normalización de direcciones del Estado argentino.

Documentación: https://www.argentina.gob.ar/georef/normalizacion-de-direcciones

Lo que aprendimos probándolo con direcciones reales de Mendoza:

- Georef no usa la ciudad escrita dentro de ``direccion`` ("San Martín 1150, Mendoza"): solo
  lee la calle y la altura. Sin el parámetro ``departamento`` elige cualquier calle con ese
  nombre en la provincia, por ejemplo en Junín o San Rafael. Por eso separamos lo que viene
  después de la primera coma y, si es un departamento conocido, lo mandamos como parámetro.
- Con ``max=1`` el primer resultado puede no tener coordenadas o ser otra calle parecida
  ("Martínez de Rozas" para "San Martín"). Pedimos varios, nos quedamos con los que tienen
  coordenadas y cuyo nombre coincide con la calle pedida, y elegimos el más parecido.
- Sin departamento, "Sarmiento 250" puede caer en San Rafael. En Mendoza no ubicamos una
  dirección que no diga su departamento: pedimos que lo agreguen.
- Una esquina puede existir en dos lugares (hay dos "Av. Colón" en Capital). Si los candidatos
  igual de buenos quedan lejos entre sí, devolvemos "ambigua" en vez de adivinar.
"""

from __future__ import annotations

import difflib
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from zonda.domain.geocoding import (
    GeocodeMatch,
    GeocodeQuery,
    GeocodeResult,
    GeocodingError,
)
from zonda.domain.models import Location
from zonda.infrastructure.routing.haversine import haversine_m

BATCH_SIZE = 1000
CANDIDATES = 10
# Candidatos igual de buenos a más de esta distancia entre sí: la dirección es ambigua.
AMBIGUITY_RADIUS_M = 1000

# Departamentos de Mendoza y cómo se los suele escribir en una dirección.
MENDOZA_DEPARTMENTS = {
    "capital": "Capital",
    "mendoza": "Capital",
    "ciudad": "Capital",
    "ciudad de mendoza": "Capital",
    "godoy cruz": "Godoy Cruz",
    "guaymallen": "Guaymallén",
    "las heras": "Las Heras",
    "lujan": "Luján de Cuyo",
    "lujan de cuyo": "Luján de Cuyo",
    "maipu": "Maipú",
    "lavalle": "Lavalle",
    "san martin": "San Martín",
    "rivadavia": "Rivadavia",
    "junin": "Junín",
    "santa rosa": "Santa Rosa",
    "la paz": "La Paz",
    "tupungato": "Tupungato",
    "tunuyan": "Tunuyán",
    "san carlos": "San Carlos",
    "san rafael": "San Rafael",
    "general alvear": "General Alvear",
    "malargue": "Malargüe",
}

# Palabras que Georef antepone o abrevia y que no ayudan a comparar nombres de calles.
IGNORED_WORDS = {
    "AV",
    "AVDA",
    "AVENIDA",
    "CALLE",
    "PJE",
    "PASAJE",
    "BV",
    "BOULEVARD",
    "DIAG",
    "GRL",
    "GRAL",
    "GENERAL",
    "PRES",
    "PRESIDENTE",
    "DR",
    "DOCTOR",
    "ING",
    "TTE",
    "CNEL",
    "CORONEL",
    "STA",
    "SANTA",
    "STO",
    "DE",
    "DEL",
    "LA",
    "LAS",
    "LOS",
    "EL",
    "Y",
}


def _plain(text: str) -> str:
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(ascii_text.replace(".", " ").upper().split())


def _words(name: str) -> list[str]:
    return [w for w in _plain(name).split() if w not in IGNORED_WORDS]


def _word_matches(asked: str, candidate: str) -> bool:
    if asked == candidate:
        return True
    # Iniciales: "E CIVIT" vale por "EMILIO CIVIT".
    if len(candidate) == 1 and asked.startswith(candidate):
        return True
    if len(asked) == 1 and candidate.startswith(asked):
        return True
    # Errores de tipeo: "SARMINETO" por "SARMIENTO".
    return len(asked) >= 5 and difflib.SequenceMatcher(None, asked, candidate).ratio() >= 0.8


def name_score(asked: str, candidate: str) -> float:
    """0 si no coincide; hasta 1 cuando el nombre de la calle es el mismo."""
    asked_words, candidate_words = _words(asked), _words(candidate)
    if not asked_words or not candidate_words:
        return 0.0
    if not all(any(_word_matches(a, c) for c in candidate_words) for a in asked_words):
        return 0.0
    # Cuantas menos palabras de más tenga el candidato, mejor:
    # "SAN MARTIN" gana sobre "INFANTA DE SAN MARTIN".
    return len(asked_words) / len(candidate_words)


@dataclass(frozen=True, slots=True)
class ParsedAddress:
    street: str
    department: str | None
    needs_department: bool


def split_address(address: str, province: str | None) -> ParsedAddress:
    """Separa la calle de la ciudad o departamento que suele ir después de una coma."""
    parts = [p.strip() for p in address.split(",") if p.strip()]
    if not parts:
        return ParsedAddress(address.strip(), None, needs_department=False)
    # Solo conocemos los departamentos de Mendoza; en otras provincias se busca sin ese dato.
    if province is not None and _plain(province) != "MENDOZA":
        return ParsedAddress(parts[0], None, needs_department=False)
    for part in reversed(parts[1:]):
        found = MENDOZA_DEPARTMENTS.get(_plain(part).lower())
        if found:
            return ParsedAddress(parts[0], found, needs_department=False)
    return ParsedAddress(parts[0], None, needs_department=True)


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

    def _payload(self, query: GeocodeQuery) -> dict[str, Any] | None:
        """El pedido para Georef, o ``None`` si a la dirección le falta el departamento."""
        province = query.province or self._default_province
        parsed = split_address(query.address, province)
        if parsed.needs_department:
            return None
        item: dict[str, Any] = {"direccion": parsed.street, "max": CANDIDATES}
        if province:
            item["provincia"] = province
        if parsed.department:
            item["departamento"] = parsed.department
        return item

    def geocode_many(self, queries: Sequence[GeocodeQuery]) -> list[GeocodeMatch]:
        matches: list[GeocodeMatch] = [GeocodeMatch.needs_area() for _ in queries]
        payloads = [(i, self._payload(q)) for i, q in enumerate(queries)]
        to_send = [(i, p) for i, p in payloads if p is not None]
        for start in range(0, len(to_send), BATCH_SIZE):
            chunk = to_send[start : start + BATCH_SIZE]
            body = {"direcciones": [p for _, p in chunk]}
            try:
                response = self._client.post(self._url, json=body)
                response.raise_for_status()
                data = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                raise GeocodingError(f"No se pudo consultar Georef: {exc}") from exc
            for (i, _), match in zip(chunk, parse_batch(data, expected=len(chunk)), strict=True):
                matches[i] = match
        return matches


def parse_batch(data: dict[str, Any], expected: int) -> list[GeocodeMatch]:
    raw = data.get("resultados")
    if not isinstance(raw, list) or len(raw) != expected:
        raise GeocodingError("Georef devolvió una respuesta inesperada")
    return [best_match(item) for item in raw]


def _asked_streets(item: dict[str, Any]) -> list[str]:
    direccion = (item.get("parametros") or {}).get("direccion") or {}
    calles = direccion.get("calles") or []
    return [c for c in calles if isinstance(c, str) and c.strip()]


def _candidate_score(asked: list[str], candidate: dict[str, Any]) -> float:
    names = [
        (candidate.get(key) or {}).get("nombre") or ""
        for key in ("calle", "calle_cruce_1", "calle_cruce_2")
    ]
    if not asked:
        return 1.0
    scores = []
    for street in asked:
        best = max((name_score(street, n) for n in names if n), default=0.0)
        if best == 0:
            return 0.0
        scores.append(best)
    return sum(scores) / len(scores)


def best_match(item: dict[str, Any]) -> GeocodeMatch:
    asked = _asked_streets(item)
    scored: list[tuple[float, Location, str]] = []
    street_without_position = False
    for candidate in item.get("direcciones") or []:
        score = _candidate_score(asked, candidate)
        if score <= 0:
            continue
        ubicacion = candidate.get("ubicacion") or {}
        lat, lon = ubicacion.get("lat"), ubicacion.get("lon")
        if lat is None or lon is None:
            # Georef conoce la calle pero no tiene ubicada esa altura.
            street_without_position = True
            continue
        location = Location(lat=float(lat), lon=float(lon))
        scored.append((score, location, str(candidate.get("nomenclatura") or "")))
    if not scored:
        return GeocodeMatch.no_position() if street_without_position else GeocodeMatch.not_found()

    top = max(s for s, _, _ in scored)
    best = [(loc, name) for s, loc, name in scored if s == top]
    first_location, first_name = best[0]
    if any(haversine_m(first_location, loc) > AMBIGUITY_RADIUS_M for loc, _ in best[1:]):
        return GeocodeMatch.ambiguous()
    return GeocodeMatch.found(GeocodeResult(first_location, first_name))


class DisabledGeocoder:
    """Para instalaciones sin geocodificación: nunca encuentra nada."""

    name = "none"

    def geocode_many(self, queries: Sequence[GeocodeQuery]) -> list[GeocodeMatch]:
        return [GeocodeMatch.not_found() for _ in queries]
