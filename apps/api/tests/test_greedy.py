from zonda.application.planning import PlanRoutes
from zonda.domain.models import Shipment, TimeWindow, Vehicle
from zonda.infrastructure.optimization.greedy import GreedyOptimizer
from zonda.infrastructure.routing.haversine import HaversineMatrixProvider

from .conftest import POINTS, make_problem

planner = PlanRoutes(HaversineMatrixProvider(), GreedyOptimizer())


def test_assigns_everything_and_respects_capacity() -> None:
    plan = planner.execute(make_problem())
    assigned = [s.shipment_id for r in plan.routes for s in r.stops]
    assert sorted(assigned) == sorted(POINTS)
    assert plan.unassigned == ()
    for route in plan.routes:
        assert route.load_kg <= 100
        assert route.stops[-1].load_after_kg == 0
        assert route.end_seconds <= 18 * 3600
    # 6 envíos de 30 kg con camionetas de 100 kg: hacen falta las dos.
    assert len(plan.routes) == 2


def test_leaves_unassigned_when_fleet_is_full() -> None:
    problem = make_problem(
        vehicles=(Vehicle(id="v1", name="Moto", depot_id="dep-1", capacity_kg=50),)
    )
    plan = planner.execute(problem)
    assert len(plan.unassigned) == 5
    assert plan.routes[0].load_kg == 30


def test_respects_skills() -> None:
    cold = Shipment(
        id="frio", location=POINTS["s1"], weight_kg=5, required_skills=frozenset({"refrigerado"})
    )
    problem = make_problem(
        vehicles=(
            Vehicle(id="comun", name="Común", depot_id="dep-1", capacity_kg=100),
            Vehicle(
                id="frigo",
                name="Frigorífico",
                depot_id="dep-1",
                capacity_kg=100,
                skills=frozenset({"refrigerado"}),
            ),
        ),
        shipments=(cold,),
    )
    plan = planner.execute(problem)
    assert [r.vehicle_id for r in plan.routes] == ["frigo"]


def test_respects_time_windows_and_waits_if_early() -> None:
    late = Shipment(
        id="tarde",
        location=POINTS["s1"],
        weight_kg=1,
        time_window=TimeWindow(14 * 3600, 15 * 3600),
    )
    impossible = Shipment(
        id="imposible",
        location=POINTS["s2"],
        weight_kg=1,
        time_window=TimeWindow(6 * 3600, 7 * 3600),
    )
    problem = make_problem(
        vehicles=(Vehicle(id="v1", name="v1", depot_id="dep-1", capacity_kg=10),),
        shipments=(late, impossible),
    )
    plan = planner.execute(problem)
    assert plan.unassigned == ("imposible",)
    stop = plan.routes[0].stops[0]
    assert stop.shipment_id == "tarde"
    # Llega antes de las 14 y espera: la ruta termina después de abrir la ventana.
    assert plan.routes[0].end_seconds > 14 * 3600


def test_empty_problem_returns_empty_plan() -> None:
    plan = planner.execute(make_problem(shipments=()))
    assert plan.routes == ()
    assert plan.unassigned == ()
