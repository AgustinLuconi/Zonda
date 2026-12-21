import pytest

from zonda.domain.indexing import problem_locations
from zonda.domain.models import Shipment, TimeWindow, Vehicle
from zonda.domain.ports import RoutingError
from zonda.infrastructure.optimization.vroom import build_request, parse_response
from zonda.infrastructure.routing.haversine import HaversineMatrixProvider

from .conftest import POINTS, make_problem


def _problem():  # type: ignore[no-untyped-def]
    return make_problem(
        vehicles=(
            Vehicle(
                id="v1",
                name="Camioneta",
                depot_id="dep-1",
                capacity_kg=100.5,
                skills=frozenset({"refrigerado"}),
            ),
        ),
        shipments=(
            Shipment(
                id="A-1",
                location=POINTS["s1"],
                weight_kg=2.25,
                time_window=TimeWindow(9 * 3600, 12 * 3600),
                required_skills=frozenset({"refrigerado"}),
                priority=10,
            ),
            Shipment(id="A-2", location=POINTS["s2"], weight_kg=1),
        ),
    )


def test_build_request_maps_ids_units_and_matrix() -> None:
    problem = _problem()
    matrix = HaversineMatrixProvider().matrix(problem_locations(problem))
    request = build_request(problem, matrix)
    payload = request.payload

    vehicle = payload["vehicles"][0]
    assert vehicle["start_index"] == 0 and vehicle["end_index"] == 0
    assert vehicle["capacity"] == [100_500]
    assert vehicle["time_window"] == [8 * 3600, 18 * 3600]
    assert vehicle["skills"] == [1]

    job = payload["jobs"][0]
    assert job["location_index"] == 1
    assert job["delivery"] == [2250]
    assert job["time_windows"] == [[9 * 3600, 12 * 3600]]
    assert job["skills"] == [1]
    assert "skills" not in payload["jobs"][1]

    assert len(payload["matrices"]["car"]["durations"]) == 3
    assert request.vehicle_ids == {1: "v1"}
    assert request.job_positions == {1: 0, 2: 1}


def test_parse_response_builds_plan() -> None:
    problem = _problem()
    matrix = HaversineMatrixProvider().matrix(problem_locations(problem))
    request = build_request(problem, matrix)
    body = {
        "code": 0,
        "routes": [
            {
                "vehicle": 1,
                "steps": [
                    {"type": "start", "arrival": 28800, "load": [2250]},
                    {"type": "job", "id": 1, "arrival": 32400, "load": [0]},
                    {"type": "end", "arrival": 33600, "load": [0]},
                ],
            }
        ],
        "unassigned": [{"id": 2}],
    }
    plan = parse_response(problem, matrix, request, body)
    route = plan.routes[0]
    assert route.vehicle_id == "v1"
    assert route.load_kg == 2.25
    assert route.duration_s == 4800
    # La distancia sale de nuestra matriz: depósito -> A-1 -> depósito.
    assert route.distance_m == matrix.distances[0][1] + matrix.distances[1][0]
    assert route.stops[0].shipment_id == "A-1"
    assert plan.unassigned == ("A-2",)
    assert plan.engine == "vroom"


def test_parse_response_error() -> None:
    problem = _problem()
    matrix = HaversineMatrixProvider().matrix(problem_locations(problem))
    with pytest.raises(RoutingError):
        parse_response(
            problem, matrix, build_request(problem, matrix), {"code": 2, "error": "malo"}
        )
