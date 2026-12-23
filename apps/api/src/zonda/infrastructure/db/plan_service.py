"""Armar y volver a optimizar planes guardados.

Lo usan la API (cuando calcula en el momento) y el proceso de segundo plano (cuando calcula
un trabajo de la cola), así las dos vías siguen exactamente las mismas reglas.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from zonda.application.planning import PlanRoutes
from zonda.domain import models as dm
from zonda.domain.ports import RouteGeometryProvider
from zonda.infrastructure.db.models import PlanRow, PlanStatus, VehicleRow
from zonda.infrastructure.db.repositories import (
    Geometries,
    load_problem,
    plan_all_shipment_ids,
    replace_plan_routes,
    save_plan,
)


class PlanError(Exception):
    """No se puede armar o cambiar el plan. ``status`` es el código HTTP que corresponde."""

    def __init__(self, message: str, status: int = 422) -> None:
        super().__init__(message)
        self.message = message
        self.status = status


NO_FLEET = "Primero cargá al menos un depósito y un vehículo"


def route_geometries(
    problem: dm.RoutingProblem, plan: dm.Plan, provider: RouteGeometryProvider
) -> Geometries:
    """Recorrido por calles de cada ruta: depósito, paradas en orden y vuelta al depósito."""
    vehicles = {v.id: v for v in problem.vehicles}
    result: dict[str, list[tuple[float, float]] | None] = {}
    for route in plan.routes:
        depot = problem.depot(vehicles[route.vehicle_id].depot_id).location
        points = [depot, *(s.location for s in route.stops), depot]
        result[route.vehicle_id] = provider.geometry(points)
    return result


def check_can_build(
    session: Session,
    vehicle_ids: Sequence[uuid.UUID] | None,
    shipment_ids: Sequence[uuid.UUID] | None,
) -> dm.RoutingProblem:
    """Valida que haya flota y envíos, y devuelve el problema a resolver."""
    if not session.scalar(select(func.count()).select_from(VehicleRow)):
        raise PlanError(NO_FLEET)
    problem = load_problem(session, vehicle_ids, shipment_ids)
    if not problem.vehicles:
        raise PlanError("Ninguno de los vehículos elegidos existe")
    if not problem.shipments:
        raise PlanError("No hay envíos pendientes para planificar")
    return problem


def build_plan(
    session: Session,
    planner: PlanRoutes,
    geometry: RouteGeometryProvider,
    *,
    vehicle_ids: Sequence[uuid.UUID] | None,
    shipment_ids: Sequence[uuid.UUID] | None,
    service_date: date,
    name: str | None,
    created_by_id: uuid.UUID | None,
) -> uuid.UUID:
    """Optimiza y guarda un plan como borrador. No hace commit."""
    problem = check_can_build(session, vehicle_ids, shipment_ids)
    plan = planner.execute(problem)
    row = save_plan(
        session,
        plan,
        geometries=route_geometries(problem, plan, geometry),
        name=name or f"Reparto del {service_date:%d/%m/%Y}",
        service_date=service_date,
        created_by_id=created_by_id,
    )
    return row.id


def draft_for_update(session: Session, plan_id: uuid.UUID) -> PlanRow:
    row = session.scalars(
        select(PlanRow).where(PlanRow.id == plan_id).with_for_update(of=PlanRow)
    ).first()
    if row is None:
        raise PlanError("No existe ese plan", status=404)
    if row.status is not PlanStatus.DRAFT:
        raise PlanError("Solo se puede cambiar un borrador", status=409)
    return row


def reoptimize_plan(
    session: Session, planner: PlanRoutes, geometry: RouteGeometryProvider, plan_id: uuid.UUID
) -> uuid.UUID:
    """Vuelve a optimizar un borrador con sus mismos envíos y los vehículos. No hace commit."""
    row = draft_for_update(session, plan_id)
    problem = load_problem(session, None, plan_all_shipment_ids(row))
    if not problem.vehicles:
        raise PlanError(NO_FLEET)
    plan = planner.execute(problem)
    replace_plan_routes(session, row, plan, route_geometries(problem, plan, geometry))
    return row.id
