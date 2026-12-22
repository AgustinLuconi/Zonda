from zonda.application.planning import PlanRoutes
from zonda.domain.models import Shipment, TimeWindow
from zonda.infrastructure.optimization.greedy import GreedyOptimizer
from zonda.infrastructure.routing.haversine import HaversineMatrixProvider

from .conftest import POINTS, make_problem

planner = PlanRoutes(HaversineMatrixProvider(), GreedyOptimizer())


def test_keeps_the_given_order_and_recomputes_totals() -> None:
    problem = make_problem()
    forward = planner.evaluate(problem, [("v1", ["s1", "s2", "s3"])])
    backward = planner.evaluate(problem, [("v1", ["s3", "s2", "s1"])])

    route = forward.routes[0]
    assert [s.shipment_id for s in route.stops] == ["s1", "s2", "s3"]
    assert [s.shipment_id for s in backward.routes[0].stops] == ["s3", "s2", "s1"]
    assert route.load_kg == 90
    assert [s.load_after_kg for s in route.stops] == [60, 30, 0]
    # Las llegadas avanzan y la vuelta al depósito cierra la ruta.
    arrivals = [s.arrival_seconds for s in route.stops]
    assert arrivals == sorted(arrivals)
    assert route.end_seconds > arrivals[-1]
    assert route.duration_s == route.end_seconds - route.start_seconds
    assert forward.engine == "manual"
    assert forward.total_distance_m == route.distance_m
    # Lo que no está en ninguna ruta queda sin asignar.
    assert sorted(forward.unassigned) == ["s4", "s5", "s6"]


def test_does_not_drop_stops_that_break_limits() -> None:
    late = Shipment(id="tarde", location=POINTS["s1"], weight_kg=500, time_window=TimeWindow(0, 60))
    problem = make_problem(shipments=(late,))
    plan = planner.evaluate(problem, [("v1", ["tarde"])])
    # Se pasa de capacidad y llega tarde, pero la ruta se respeta: la API lo marca como aviso.
    assert plan.routes[0].load_kg == 500
    assert plan.routes[0].stops[0].arrival_seconds > 60
    assert plan.unassigned == ()


def test_waits_for_the_window_before_serving() -> None:
    afternoon = Shipment(
        id="tarde",
        location=POINTS["s1"],
        weight_kg=1,
        service_seconds=300,
        time_window=TimeWindow(14 * 3600, 15 * 3600),
    )
    problem = make_problem(shipments=(afternoon,))
    route = planner.evaluate(problem, [("v1", ["tarde"])]).routes[0]
    assert route.stops[0].arrival_seconds < 14 * 3600
    assert route.end_seconds > 14 * 3600 + 300


def test_skips_empty_routes() -> None:
    plan = planner.evaluate(make_problem(), [("v1", []), ("v2", ["s1"])])
    assert [r.vehicle_id for r in plan.routes] == ["v2"]
