from __future__ import annotations

import pytest

from zonda.domain.models import Depot, Location, RoutingProblem, Shipment, TimeWindow, Vehicle

# Centro de Mendoza (Plaza Independencia) y puntos de Ciudad, Godoy Cruz, Guaymallén y Las Heras.
DEPOT = Depot(id="dep-1", name="Depósito Centro", location=Location(-32.8895, -68.8458))
POINTS = {
    "s1": Location(-32.8908, -68.8272),
    "s2": Location(-32.9268, -68.8445),
    "s3": Location(-32.8964, -68.8059),
    "s4": Location(-32.8550, -68.8270),
    "s5": Location(-32.9100, -68.8600),
    "s6": Location(-32.8700, -68.8500),
}


def make_problem(
    *,
    vehicles: tuple[Vehicle, ...] | None = None,
    shipments: tuple[Shipment, ...] | None = None,
) -> RoutingProblem:
    default_vehicles = (
        Vehicle(id="v1", name="Camioneta 1", depot_id="dep-1", capacity_kg=100),
        Vehicle(id="v2", name="Camioneta 2", depot_id="dep-1", capacity_kg=100),
    )
    default_shipments = tuple(
        Shipment(id=sid, location=loc, weight_kg=30) for sid, loc in POINTS.items()
    )
    return RoutingProblem(
        depots=(DEPOT,),
        vehicles=vehicles if vehicles is not None else default_vehicles,
        shipments=shipments if shipments is not None else default_shipments,
    )


@pytest.fixture
def problem() -> RoutingProblem:
    return make_problem()


@pytest.fixture
def morning() -> TimeWindow:
    return TimeWindow(9 * 3600, 12 * 3600)
