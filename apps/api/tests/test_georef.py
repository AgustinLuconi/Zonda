import json
from pathlib import Path

import httpx
import pytest

from zonda.domain.geocoding import GeocodeQuery, GeocodingError, MatchStatus
from zonda.infrastructure.geocoding.georef import (
    BATCH_SIZE,
    DisabledGeocoder,
    GeorefGeocoder,
    name_score,
    split_address,
)

# Respuesta real de Georef para 12 direcciones de Mendoza, grabada el 22 de diciembre de 2026.
FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "georef_mendoza.json").read_text())


def make(handler):  # type: ignore[no-untyped-def]
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return GeorefGeocoder(
        "https://georef.test/api/v2.0/", default_province="Mendoza", client=client
    )


def replay(request: httpx.Request) -> httpx.Response:
    assert json.loads(request.content) == FIXTURE["pedido"]
    return httpx.Response(200, json=FIXTURE["respuesta"])


def test_real_mendoza_addresses() -> None:
    matches = make(replay).geocode_many([GeocodeQuery(a) for a in FIXTURE["direcciones"]])
    by_address = dict(zip(FIXTURE["direcciones"], matches, strict=True))

    found = {a: m for a, m in by_address.items() if m.status is MatchStatus.FOUND}
    assert len(found) == 10

    # Comparadas con la posición de esas mismas direcciones en otro mapa: menos de 100 m.
    civit = found["Av. Emilio Civit 600, Mendoza"].result
    assert civit is not None
    assert civit.location.lat == pytest.approx(-32.8873, abs=0.001)
    assert civit.location.lon == pytest.approx(-68.8589, abs=0.001)
    lujan = found["Roque Sáenz Peña 1000, Luján de Cuyo"].result
    assert lujan is not None
    assert lujan.location.lat == pytest.approx(-33.0359, abs=0.001)

    # Cada una cae en el departamento que dice la dirección.
    expected_department = {
        "Av. San Martín 1150, Mendoza": "Capital",
        "Bandera de los Andes 2500, Guaymallén": "Guaymallén",
        "Ozamis 800, Maipú": "Maipú",
        "Perito Moreno 500, Godoy Cruz": "Godoy Cruz",
    }
    for address, department in expected_department.items():
        result = found[address].result
        assert result is not None
        assert department in result.normalized_address

    # Mal escrita: igual la encuentra.
    typo = found["Sarmineto 250, Mendoza"].result
    assert typo is not None and typo.normalized_address.startswith("SARMIENTO 250")

    # Hay dos "Av. Colón" en Capital: no adivina.
    assert by_address["San Martín esquina Colón, Mendoza"].status is MatchStatus.AMBIGUOUS
    assert by_address["Calle Inventada 123, Mendoza"].status is MatchStatus.NOT_FOUND


def test_sends_street_and_department_separately() -> None:
    first = FIXTURE["pedido"]["direcciones"][0]
    assert first == {
        "direccion": "Av. San Martín 1150",
        "max": 10,
        "provincia": "Mendoza",
        "departamento": "Capital",
    }


def test_address_without_department_is_not_sent() -> None:
    def fail(_: httpx.Request) -> httpx.Response:
        raise AssertionError("no tendría que consultar a Georef")

    match = make(fail).geocode_many([GeocodeQuery("Sarmiento 250")])[0]
    assert match.status is MatchStatus.NEEDS_AREA


def test_other_provinces_are_searched_without_department() -> None:
    parsed = split_address("Belgrano 100, Rivadavia", province="San Juan")
    assert parsed.department is None
    assert not parsed.needs_department


@pytest.mark.parametrize(
    ("address", "department"),
    [
        ("San Martín 10, Mendoza", "Capital"),
        ("San Martín 10, Ciudad", "Capital"),
        ("Belgrano 5, Guaymallen", "Guaymallén"),
        ("Belgrano 5, Barrio Bombal, Godoy Cruz", "Godoy Cruz"),
        ("Mitre 50, Lujan", "Luján de Cuyo"),
    ],
)
def test_split_address(address: str, department: str) -> None:
    assert split_address(address, None).department == department


def test_name_score() -> None:
    assert name_score("San Martín", "AV GRL SAN MARTIN") == 1
    assert name_score("Emilio Civit", "AV E CIVIT") == 1
    assert name_score("Sarmineto", "SARMIENTO") == 1
    assert name_score("San Martín", "MARTINEZ DE ROZAS") == 0
    assert 0 < name_score("San Martín", "INFANTA DE SAN MARTIN") < 1


def test_skips_other_streets_and_missing_coordinates() -> None:
    body = {
        "resultados": [
            {
                "parametros": {"direccion": {"calles": ["San Martín"]}},
                "direcciones": [
                    {"calle": {"nombre": "AV GRL SAN MARTIN"}, "ubicacion": {"lat": None}},
                    {
                        "calle": {"nombre": "MARTINEZ DE ROZAS"},
                        "nomenclatura": "MARTINEZ DE ROZAS 1150",
                        "ubicacion": {"lat": -32.88, "lon": -68.85},
                    },
                ],
            }
        ]
    }
    match = make(lambda _: httpx.Response(200, json=body)).geocode_many(
        [GeocodeQuery("San Martín 1150, Mendoza")]
    )[0]
    # Ni la otra calle ni la que no tiene coordenadas sirven, pero la calle existe.
    assert match.status is MatchStatus.NO_POSITION


def test_only_other_streets_is_not_found() -> None:
    body = {
        "resultados": [
            {
                "parametros": {"direccion": {"calles": ["San Martín"]}},
                "direcciones": [
                    {
                        "calle": {"nombre": "MARTINEZ DE ROZAS"},
                        "ubicacion": {"lat": -32.88, "lon": -68.85},
                    },
                ],
            }
        ]
    }
    match = make(lambda _: httpx.Response(200, json=body)).geocode_many(
        [GeocodeQuery("San Martín 1150, Mendoza")]
    )[0]
    assert match.status is MatchStatus.NOT_FOUND


def test_splits_large_batches() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        size = len(json.loads(request.content)["direcciones"])
        calls.append(size)
        return httpx.Response(200, json={"resultados": [{"direcciones": []}] * size})

    queries = [GeocodeQuery(f"Calle {i}, Mendoza") for i in range(BATCH_SIZE + 5)]
    matches = make(handler).geocode_many(queries)
    assert calls == [BATCH_SIZE, 5]
    assert len(matches) == BATCH_SIZE + 5


@pytest.mark.parametrize(
    "response",
    [httpx.Response(500, text="error"), httpx.Response(200, json={"resultados": []})],
)
def test_service_errors(response: httpx.Response) -> None:
    with pytest.raises(GeocodingError):
        make(lambda _: response).geocode_many([GeocodeQuery("San Martín 1200, Mendoza")])


def test_disabled_geocoder_finds_nothing() -> None:
    matches = DisabledGeocoder().geocode_many([GeocodeQuery("x"), GeocodeQuery("y")])
    assert [m.status for m in matches] == [MatchStatus.NOT_FOUND, MatchStatus.NOT_FOUND]
