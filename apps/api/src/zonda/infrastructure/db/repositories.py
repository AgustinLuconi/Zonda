"""Acceso a datos. Convierte entre filas de la base y entidades del dominio."""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from zonda.domain import models as dm
from zonda.infrastructure.db.geo import from_point
from zonda.infrastructure.db.models import (
    DepotRow,
    PlanRouteRow,
    PlanRow,
    PlanStatus,
    PlanStopRow,
    ShipmentRow,
    ShipmentStatus,
    VehicleRow,
)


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


Geometries = Mapping[str, list[tuple[float, float]] | None]
"""Recorrido por calles de cada ruta, por id de vehículo."""


def _route_rows(plan: dm.Plan, geometries: Geometries) -> list[PlanRouteRow]:
    return [
        PlanRouteRow(
            position=position,
            vehicle_id=uuid.UUID(route.vehicle_id),
            distance_m=route.distance_m,
            duration_s=route.duration_s,
            start_seconds=route.start_seconds,
            end_seconds=route.end_seconds,
            load_kg=route.load_kg,
            geometry=_geometry_json(geometries.get(route.vehicle_id)),
            stops=[
                PlanStopRow(
                    sequence=sequence,
                    shipment_id=uuid.UUID(stop.shipment_id),
                    arrival_seconds=stop.arrival_seconds,
                    load_after_kg=stop.load_after_kg,
                )
                for sequence, stop in enumerate(route.stops, start=1)
            ],
        )
        for position, route in enumerate(plan.routes, start=1)
    ]


def _geometry_json(coords: list[tuple[float, float]] | None) -> list[list[float]] | None:
    return [[lon, lat] for lon, lat in coords] if coords else None


def save_plan(
    session: Session,
    plan: dm.Plan,
    *,
    geometries: Geometries,
    name: str,
    service_date: date,
    created_by_id: uuid.UUID | None,
) -> PlanRow:
    """Guarda un plan calculado como borrador, con sus rutas y paradas en orden."""
    row = PlanRow(
        name=name,
        service_date=service_date,
        status=PlanStatus.DRAFT,
        engine=plan.engine,
        total_distance_m=plan.total_distance_m,
        total_duration_s=plan.total_duration_s,
        unassigned_ids=[uuid.UUID(i) for i in plan.unassigned],
        created_by_id=created_by_id,
        routes=_route_rows(plan, geometries),
    )
    session.add(row)
    session.flush()
    return row


def replace_plan_routes(
    session: Session, row: PlanRow, plan: dm.Plan, geometries: Geometries
) -> None:
    """Reemplaza las rutas de un borrador por las de ``plan`` (ajuste manual o re-optimización)."""
    row.routes.clear()
    session.flush()  # borra las rutas viejas antes de insertar las nuevas en las mismas posiciones
    row.routes.extend(_route_rows(plan, geometries))
    row.engine = plan.engine
    row.total_distance_m = plan.total_distance_m
    row.total_duration_s = plan.total_duration_s
    row.unassigned_ids = [uuid.UUID(i) for i in plan.unassigned]
    session.flush()


def plan_all_shipment_ids(row: PlanRow) -> list[uuid.UUID]:
    """Todos los envíos del plan: los de las rutas y los que quedaron sin asignar."""
    return plan_shipment_ids(row) + list(row.unassigned_ids)


def plan_shipment_ids(row: PlanRow) -> list[uuid.UUID]:
    return [stop.shipment_id for route in row.routes for stop in route.stops]
