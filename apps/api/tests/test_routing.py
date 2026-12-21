import pytest

from zonda.domain.models import Location
from zonda.domain.ports import RoutingError
from zonda.infrastructure.routing.haversine import HaversineMatrixProvider, haversine_m
from zonda.infrastructure.routing.osrm import OsrmMatrixProvider, parse_osrm_table

MENDOZA = Location(-32.8895, -68.8458)
SAN_RAFAEL = Location(-34.6177, -68.3301)


def test_haversine_distance_mendoza_san_rafael() -> None:
    # En línea recta son unos 197 km.
    assert 190_000 < haversine_m(MENDOZA, SAN_RAFAEL) < 205_000


def test_haversine_matrix_is_symmetric_with_zero_diagonal() -> None:
    matrix = HaversineMatrixProvider(speed_kmh=36, detour_factor=1.0).matrix([MENDOZA, SAN_RAFAEL])
    assert matrix.durations[0][0] == 0
    assert matrix.distances[0][1] == matrix.distances[1][0]
    # 36 km/h son 10 m/s.
    assert matrix.durations[0][1] == round(matrix.distances[0][1] / 10)


def test_osrm_url_uses_lon_lat_order() -> None:
    provider = OsrmMatrixProvider("http://osrm:5000/")
    url = provider._url([MENDOZA])
    assert url == "http://osrm:5000/table/v1/driving/-68.845800,-32.889500"


def test_parse_osrm_table_ok() -> None:
    matrix = parse_osrm_table(
        {"code": "Ok", "durations": [[0, 10.4], [11.6, 0]], "distances": [[0, 99.5], [101, 0]]}
    )
    assert matrix.durations == ((0, 10), (12, 0))
    assert matrix.distances == ((0, 100), (101, 0))


def test_parse_osrm_table_errors() -> None:
    with pytest.raises(RoutingError):
        parse_osrm_table({"code": "InvalidQuery", "message": "x"})
    with pytest.raises(RoutingError, match="no encontró camino"):
        parse_osrm_table(
            {"code": "Ok", "durations": [[0, None], [1, 0]], "distances": [[0, 1], [1, 0]]}
        )
