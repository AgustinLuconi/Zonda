import json

import httpx
import pytest

from zonda.domain.geocoding import GeocodeQuery, GeocodingError
from zonda.infrastructure.geocoding.georef import BATCH_SIZE, DisabledGeocoder, GeorefGeocoder

# Forma de la respuesta según la documentación de Georef (consulta por lotes).
FOUND = {
    "cantidad": 1,
    "direcciones": [
        {
            "nomenclatura": "SAN MARTIN 1200, Capital, Mendoza",
            "ubicacion": {"lat": -32.8895, "lon": -68.8458},
        }
    ],
}
NOT_FOUND = {"cantidad": 0, "direcciones": []}
NO_COORDS = {"cantidad": 1, "direcciones": [{"nomenclatura": "X", "ubicacion": {"lat": None}}]}


def make(handler):  # type: ignore[no-untyped-def]
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GeorefGeocoder(
        "https://georef.test/api/v2.0/", default_province="Mendoza", client=client
    )


def test_batch_request_and_parsing() -> None:
    seen: list[dict] = []  # type: ignore[type-arg]

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://georef.test/api/v2.0/direcciones"
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={"resultados": [FOUND, NOT_FOUND, NO_COORDS]})

    results = make(handler).geocode_many(
        [
            GeocodeQuery("San Martín 1200"),
            GeocodeQuery("Calle Inventada 1"),
            GeocodeQuery("Belgrano 10", province="San Juan"),
        ]
    )
    sent = seen[0]["direcciones"]
    assert sent[0] == {"direccion": "San Martín 1200", "max": 1, "provincia": "Mendoza"}
    assert sent[2]["provincia"] == "San Juan"

    assert results[0] is not None
    assert results[0].location.lat == -32.8895
    assert results[0].normalized_address.startswith("SAN MARTIN 1200")
    assert results[1] is None
    assert results[2] is None


def test_splits_large_batches() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        size = len(json.loads(request.content)["direcciones"])
        calls.append(size)
        return httpx.Response(200, json={"resultados": [NOT_FOUND] * size})

    results = make(handler).geocode_many(
        [GeocodeQuery(f"Calle {i}") for i in range(BATCH_SIZE + 5)]
    )
    assert calls == [BATCH_SIZE, 5]
    assert len(results) == BATCH_SIZE + 5


@pytest.mark.parametrize(
    "response",
    [httpx.Response(500, text="error"), httpx.Response(200, json={"resultados": []})],
)
def test_service_errors(response: httpx.Response) -> None:
    with pytest.raises(GeocodingError):
        make(lambda _: response).geocode_many([GeocodeQuery("San Martín 1200")])


def test_disabled_geocoder_finds_nothing() -> None:
    assert DisabledGeocoder().geocode_many([GeocodeQuery("x"), GeocodeQuery("y")]) == [None, None]
