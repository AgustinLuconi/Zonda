import pytest

from zonda.domain.models import (
    Depot,
    Location,
    RoutingProblem,
    Shipment,
    TimeWindow,
    TravelMatrix,
    Vehicle,
)


def test_location_rejects_out_of_range() -> None:
    with pytest.raises(ValueError):
        Location(lat=95, lon=0)
    with pytest.raises(ValueError):
        Location(lat=0, lon=-200)


def test_time_window_must_be_ordered() -> None:
    with pytest.raises(ValueError):
        TimeWindow(start=10, end=5)


def test_vehicle_needs_positive_capacity() -> None:
    with pytest.raises(ValueError):
        Vehicle(id="v", name="v", depot_id="d", capacity_kg=0)


def test_shipment_validations() -> None:
    loc = Location(0, 0)
    with pytest.raises(ValueError):
        Shipment(id="s", location=loc, weight_kg=-1)
    with pytest.raises(ValueError):
        Shipment(id="s", location=loc, weight_kg=1, priority=101)


def test_problem_checks_depots_and_duplicate_shipments() -> None:
    depot = Depot(id="d", name="d", location=Location(0, 0))
    with pytest.raises(ValueError, match="depósito inexistente"):
        RoutingProblem(
            depots=(depot,),
            vehicles=(Vehicle(id="v", name="v", depot_id="otro", capacity_kg=1),),
            shipments=(),
        )
    shipment = Shipment(id="s", location=Location(0, 0), weight_kg=1)
    with pytest.raises(ValueError, match="mismo id"):
        RoutingProblem(depots=(depot,), vehicles=(), shipments=(shipment, shipment))


def test_travel_matrix_must_be_square() -> None:
    with pytest.raises(ValueError):
        TravelMatrix(durations=((0, 1),), distances=((0, 1),))
