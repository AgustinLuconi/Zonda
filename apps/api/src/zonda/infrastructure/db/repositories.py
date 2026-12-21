"""Acceso a datos. Convierte entre filas de la base y entidades del dominio."""

from __future__ import annotations

import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from zonda.domain import models as dm
from zonda.infrastructure.db.geo import from_point
from zonda.infrastructure.db.models import DepotRow, ShipmentRow, ShipmentStatus, VehicleRow


def depot_to_domain(row: DepotRow) -> dm.Depot:
    return dm.Depot(id=str(row.id), name=row.name, location=from_point(row.location))


def vehicle_to_domain(row: VehicleRow) -> dm.Vehicle:
    return dm.Vehicle(
        id=str(row.id),
        name=row.name,
        depot_id=str(row.depot_id),
        capacity_kg=row.capacity_kg,
        shift=dm.TimeWindow(row.shift_start, row.shift_end),
        skills=frozenset(row.skills),
    )


def shipment_to_domain(row: ShipmentRow) -> dm.Shipment:
    window = (
        dm.TimeWindow(row.window_start, row.window_end)
        if row.window_start is not None and row.window_end is not None
        else None
    )
    return dm.Shipment(
        id=str(row.id),
        location=from_point(row.location),
        weight_kg=row.weight_kg,
        service_seconds=row.service_seconds,
        time_window=window,
        required_skills=frozenset(row.required_skills),
        priority=row.priority,
    )


def load_problem(
    session: Session,
    vehicle_ids: Sequence[uuid.UUID] | None = None,
    shipment_ids: Sequence[uuid.UUID] | None = None,
) -> dm.RoutingProblem:
    """Arma el problema del día con lo guardado en la base."""
    vehicle_query = select(VehicleRow).order_by(VehicleRow.name)
    if vehicle_ids is not None:
        vehicle_query = vehicle_query.where(VehicleRow.id.in_(vehicle_ids))
    vehicles = session.scalars(vehicle_query).all()

    shipment_query = select(ShipmentRow).order_by(ShipmentRow.created_at)
    if shipment_ids is not None:
        shipment_query = shipment_query.where(ShipmentRow.id.in_(shipment_ids))
    else:
        shipment_query = shipment_query.where(ShipmentRow.status == ShipmentStatus.PENDING)
    shipments = session.scalars(shipment_query).all()

    depot_ids = {v.depot_id for v in vehicles}
    depots = (
        session.scalars(select(DepotRow).where(DepotRow.id.in_(depot_ids))).all()
        if depot_ids
        else []
    )

    return dm.RoutingProblem(
        depots=tuple(depot_to_domain(d) for d in depots),
        vehicles=tuple(vehicle_to_domain(v) for v in vehicles),
        shipments=tuple(shipment_to_domain(s) for s in shipments),
    )
