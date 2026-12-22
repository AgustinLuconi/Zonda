from typing import Any

import httpx
import pytest

from zonda.domain.models import Location
from zonda.infrastructure.routing import geometry as geo
from zonda.infrastructure.routing.geometry import NoGeometry, OsrmGeometryProvider, parse_osrm_route

A = Location(-32.8895, -68.8458)
B = Location(-32.9268, -68.8445)


def test_parse_osrm_route() -> None:
    body = {
        "code": "Ok",
        "routes": [
            {"geometry": {"type": "LineString", "coordinates": [[-68.84, -32.88], [-68.85, -32.9]]}}
        ],
    }
    assert parse_osrm_route(body) == [(-68.84, -32.88), (-68.85, -32.9)]


@pytest.mark.parametrize(
    "body",
    [
        {"code": "NoRoute", "message": "sin camino"},
        {"code": "Ok", "routes": []},
        {"code": "Ok", "routes": [{"geometry": {"coordinates": [[-68.8, -32.8]]}}]},
    ],
)
def test_parse_osrm_route_errors(body: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        parse_osrm_route(body)


def test_osrm_asks_for_the_full_street_geometry(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, dict[str, str]]] = []

    def fake_get(url: str, params: dict[str, str], timeout: float) -> httpx.Response:
        calls.append((url, params))
        body = {"code": "Ok", "routes": [{"geometry": {"coordinates": [[1, 2], [3, 4], [5, 6]]}}]}
        return httpx.Response(200, json=body, request=httpx.Request("GET", url))

    monkeypatch.setattr(geo.httpx, "get", fake_get)
    coords = OsrmGeometryProvider("http://osrm:5000/").geometry([A, B, A])
    assert coords == [(1, 2), (3, 4), (5, 6)]
    url, params = calls[0]
    assert (
        url
        == "http://osrm:5000/route/v1/driving/-68.845800,-32.889500;-68.844500,-32.926800;-68.845800,-32.889500"
    )
    assert params["overview"] == "full"
    assert params["geometries"] == "geojson"


def test_osrm_failure_leaves_the_route_without_geometry(monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(url: str, params: dict[str, str], timeout: float) -> httpx.Response:
        raise httpx.ConnectError("sin conexión")

    monkeypatch.setattr(geo.httpx, "get", broken)
    assert OsrmGeometryProvider("http://osrm:5000").geometry([A, B]) is None


def test_no_geometry_without_osrm() -> None:
    assert NoGeometry().geometry([A, B]) is None
    assert OsrmGeometryProvider("http://osrm:5000").geometry([A]) is None
