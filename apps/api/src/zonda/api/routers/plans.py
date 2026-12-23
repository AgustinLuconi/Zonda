"""Planificación: vista previa sin guardar, y planes guardados con sus rutas y paradas."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from zonda.api.auth import CurrentUser, Staff
from zonda.api.deps import get_geometry_provider, get_media_store, get_planner
from zonda.api.schemas import (
    DepotOut,
    LocationSchema,
    PlanCreate,
    PlanDetailOut,
    PlanOut,
    PlanPreviewIn,
    PlanRoutesUpdate,
    PlanStatusName,
    PlanSummaryOut,
    SavedRouteOut,
    SavedStopOut,
    UnassignedOut,
    seconds_to_clock,
)
from zonda.application.planning import PlanRoutes
from zonda.config import Settings, get_settings
from zonda.domain import models as dm
from zonda.domain.ports import RouteGeometryProvider
from zonda.infrastructure.db.geo import from_point
from zonda.infrastructure.db.models import (
    DepotRow,
    PlanRouteRow,
    PlanRow,
    PlanStatus,
    PlanStopRow,
    ShipmentRow,
    ShipmentStatus,
    StopStatus,
    VehicleRow,
)
from zonda.infrastructure.db.repositories import (
    Geometries,
    load_problem,
    plan_all_shipment_ids,
    plan_shipment_ids,
    replace_plan_routes,
    save_plan,
)
from zonda.infrastructure.db.session import get_session
from zonda.infrastructure.media import MediaStore, media_type

router = APIRouter(prefix="/plans", tags=["planificación"], dependencies=[Staff])

Planner = Annotated[PlanRoutes, Depends(get_planner)]
Geometry = Annotated[RouteGeometryProvider, Depends(get_geometry_provider)]
DB = Annotated[Session, Depends(get_session)]

_WITH_STOPS = (
    selectinload(PlanRow.routes).selectinload(PlanRouteRow.vehicle),
    selectinload(PlanRow.routes)
    .selectinload(PlanRouteRow.stops)
    .selectinload(PlanStopRow.shipment),
)


@router.post("/preview", response_model=PlanOut)
def preview_plan(body: PlanPreviewIn, planner: Planner) -> PlanOut:
    """Planifica con los datos que vienen en el pedido, sin leer ni guardar en la base."""
    return PlanOut.from_domain(planner.execute(body.to_domain()))


def _summary(row: PlanRow) -> PlanSummaryOut:
    return PlanSummaryOut(
        id=row.id,
        name=row.name,
        service_date=row.service_date,
        status=row.status.value,
        engine=row.engine,
        total_distance_m=row.total_distance_m,
        total_duration_s=row.total_duration_s,
        route_count=len(row.routes),
        stop_count=sum(len(r.stops) for r in row.routes),
        unassigned_count=len(row.unassigned_ids),
        created_at=row.created_at,
        confirmed_at=row.confirmed_at,
    )


def _geometries(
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


def _route_warnings(route: PlanRouteRow) -> list[str]:
    vehicle = route.vehicle
    warnings: list[str] = []
    if route.load_kg > vehicle.capacity_kg + 1e-6:
        warnings.append(
            f"Lleva {route.load_kg:g} kg y su capacidad es de {vehicle.capacity_kg:g} kg"
        )
    for stop in route.stops:
        shipment = stop.shipment
        if shipment.window_end is not None and stop.arrival_seconds > shipment.window_end:
            warnings.append(
                f"Llega a {shipment.reference} a las {seconds_to_clock(stop.arrival_seconds)}, "
                f"después de su horario (hasta las {seconds_to_clock(shipment.window_end)})"
            )
        missing = set(shipment.required_skills) - set(vehicle.skills)
        if missing:
            warnings.append(f"{shipment.reference} necesita {', '.join(sorted(missing))}")
    if route.end_seconds > vehicle.shift_end:
        warnings.append(
            f"Vuelve a las {seconds_to_clock(route.end_seconds)}, "
            f"después del fin de su jornada ({seconds_to_clock(vehicle.shift_end)})"
        )
    return warnings


def _detail(session: Session, row: PlanRow) -> PlanDetailOut:
    unassigned = (
        session.scalars(
            select(ShipmentRow)
            .where(ShipmentRow.id.in_(row.unassigned_ids))
            .order_by(ShipmentRow.reference)
        ).all()
        if row.unassigned_ids
        else []
    )
    depot_ids = {r.vehicle.depot_id for r in row.routes}
    depots = (
        session.scalars(select(DepotRow).where(DepotRow.id.in_(depot_ids))).all()
        if depot_ids
        else []
    )
    return PlanDetailOut(
        **_summary(row).model_dump(),
        depots=[
            DepotOut(
                id=d.id,
                name=d.name,
                address=d.address,
                location=LocationSchema.from_domain(from_point(d.location)),
            )
            for d in depots
        ],
        routes=[
            SavedRouteOut(
                id=r.id,
                vehicle_id=r.vehicle_id,
                vehicle_name=r.vehicle.name,
                depot_id=r.vehicle.depot_id,
                distance_m=r.distance_m,
                duration_s=r.duration_s,
                start=seconds_to_clock(r.start_seconds),
                end=seconds_to_clock(r.end_seconds),
                load_kg=r.load_kg,
                warnings=_route_warnings(r),
                geometry=[(lon, lat) for lon, lat in r.geometry] if r.geometry else None,
                stops=[
                    SavedStopOut(
                        id=s.id,
                        sequence=s.sequence,
                        shipment_id=s.shipment_id,
                        reference=s.shipment.reference,
                        recipient_name=s.shipment.recipient_name,
                        address=s.shipment.address,
                        location=LocationSchema.from_domain(from_point(s.shipment.location)),
                        arrival=seconds_to_clock(s.arrival_seconds),
                        load_after_kg=s.load_after_kg,
                        status=s.status.value,
                        note=s.note,
                        received_by=s.received_by,
                        has_photo=s.photo_path is not None,
                        has_signature=s.signature_path is not None,
                    )
                    for s in r.stops
                ],
            )
            for r in row.routes
        ],
        unassigned=[UnassignedOut(shipment_id=s.id, reference=s.reference) for s in unassigned],
    )


def _get_plan(session: Session, plan_id: uuid.UUID, *, lock: bool = False) -> PlanRow:
    query = select(PlanRow).where(PlanRow.id == plan_id).options(*_WITH_STOPS)
    if lock:
        query = query.with_for_update(of=PlanRow)
    row = session.scalars(query).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe ese plan")
    return row


@router.get("", response_model=list[PlanSummaryOut])
def list_plans(
    session: DB,
    plan_status: Annotated[PlanStatusName | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[PlanSummaryOut]:
    """Planes guardados, los más nuevos primero."""
    query = (
        select(PlanRow)
        .options(selectinload(PlanRow.routes).selectinload(PlanRouteRow.stops))
        .order_by(PlanRow.service_date.desc(), PlanRow.created_at.desc())
        .limit(limit)
    )
    if plan_status is not None:
        query = query.where(PlanRow.status == PlanStatus(plan_status))
    return [_summary(row) for row in session.scalars(query).all()]


@router.post("", response_model=PlanDetailOut, status_code=status.HTTP_201_CREATED)
def create_plan(
    body: PlanCreate,
    planner: Planner,
    session: DB,
    user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
    geometry: Geometry,
) -> PlanDetailOut:
    """Arma las rutas con lo guardado y las deja como borrador para revisar."""
    has_vehicles = session.scalar(select(func.count()).select_from(VehicleRow))
    if not has_vehicles:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Primero cargá al menos un depósito y un vehículo",
        )
    problem = load_problem(session, body.vehicle_ids, body.shipment_ids)
    if not problem.vehicles:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Ninguno de los vehículos elegidos existe"
        )
    if not problem.shipments:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "No hay envíos pendientes para planificar"
        )

    service_date = body.service_date or datetime.now(ZoneInfo(settings.timezone)).date()
    name = body.name or f"Reparto del {service_date:%d/%m/%Y}"
    plan = planner.execute(problem)
    row = save_plan(
        session,
        plan,
        geometries=_geometries(problem, plan, geometry),
        name=name,
        service_date=service_date,
        created_by_id=uuid.UUID(user.id),
    )
    session.commit()
    return _detail(session, _get_plan(session, row.id))


@router.get("/{plan_id}", response_model=PlanDetailOut)
def get_plan(plan_id: uuid.UUID, session: DB) -> PlanDetailOut:
    return _detail(session, _get_plan(session, plan_id))


def _require_draft(row: PlanRow) -> None:
    if row.status is not PlanStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se puede cambiar un borrador")


@router.put("/{plan_id}/routes", response_model=PlanDetailOut)
def update_routes(
    plan_id: uuid.UUID,
    body: PlanRoutesUpdate,
    planner: Planner,
    session: DB,
    geometry: Geometry,
) -> PlanDetailOut:
    """Ajuste manual: guarda las rutas en el orden que vienen y recalcula horarios y cargas."""
    row = _get_plan(session, plan_id, lock=True)
    _require_draft(row)

    vehicle_ids = [r.vehicle_id for r in body.routes]
    if len(vehicle_ids) != len(set(vehicle_ids)):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Un vehículo aparece en dos rutas"
        )
    assigned = [s for r in body.routes for s in r.shipment_ids]
    if len(assigned) != len(set(assigned)):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Un envío aparece dos veces")
    plan_shipments = plan_all_shipment_ids(row)
    if not set(assigned) <= set(plan_shipments):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Hay envíos que no son de este plan"
        )

    problem = load_problem(session, vehicle_ids, plan_shipments)
    if len(problem.vehicles) != len(vehicle_ids):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Alguno de los vehículos no existe"
        )
    assignment = [(str(r.vehicle_id), [str(s) for s in r.shipment_ids]) for r in body.routes]
    plan = planner.evaluate(problem, assignment)
    replace_plan_routes(session, row, plan, _geometries(problem, plan, geometry))
    session.commit()
    return _detail(session, _get_plan(session, plan_id))


@router.post("/{plan_id}/reoptimize", response_model=PlanDetailOut)
def reoptimize_plan(
    plan_id: uuid.UUID, planner: Planner, session: DB, geometry: Geometry
) -> PlanDetailOut:
    """Vuelve a optimizar un borrador con sus mismos envíos y todos los vehículos."""
    row = _get_plan(session, plan_id, lock=True)
    _require_draft(row)
    problem = load_problem(session, None, plan_all_shipment_ids(row))
    if not problem.vehicles:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Primero cargá al menos un depósito y un vehículo",
        )
    plan = planner.execute(problem)
    replace_plan_routes(session, row, plan, _geometries(problem, plan, geometry))
    session.commit()
    return _detail(session, _get_plan(session, plan_id))


@router.post("/{plan_id}/confirm", response_model=PlanDetailOut)
def confirm_plan(plan_id: uuid.UUID, session: DB) -> PlanDetailOut:
    """Confirma un borrador: sus envíos pasan a "planificado"."""
    row = _get_plan(session, plan_id, lock=True)
    if row.status is not PlanStatus.DRAFT:
        raise HTTPException(status.HTTP_409_CONFLICT, "Solo se puede confirmar un borrador")

    ids = plan_shipment_ids(row)
    shipments = session.scalars(
        select(ShipmentRow).where(ShipmentRow.id.in_(ids)).with_for_update()
    ).all()
    busy = sorted(s.reference for s in shipments if s.status is not ShipmentStatus.PENDING)
    if busy:
        listed = ", ".join(busy[:10]) + ("…" if len(busy) > 10 else "")
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Estos envíos ya no están pendientes: {listed}. Armá el plan de nuevo.",
        )
    for shipment in shipments:
        shipment.status = ShipmentStatus.PLANNED
    row.status = PlanStatus.CONFIRMED
    row.confirmed_at = datetime.now(UTC)
    session.commit()
    return _detail(session, _get_plan(session, plan_id))


@router.post("/{plan_id}/cancel", response_model=PlanDetailOut)
def cancel_plan(plan_id: uuid.UUID, session: DB) -> PlanDetailOut:
    """Anula un plan confirmado: sus envíos que seguían planificados vuelven a pendientes."""
    row = _get_plan(session, plan_id, lock=True)
    if row.status is not PlanStatus.CONFIRMED:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Solo se anula un plan confirmado; un borrador se descarta",
        )
    done = [s for r in row.routes for s in r.stops if s.status is not StopStatus.PENDING]
    if done:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"No se puede anular: el chofer ya marcó {len(done)} parada(s) como entregadas "
            "o no entregadas",
        )
    shipments = session.scalars(
        select(ShipmentRow)
        .where(ShipmentRow.id.in_(plan_shipment_ids(row)))
        .where(ShipmentRow.status == ShipmentStatus.PLANNED)
        .with_for_update()
    ).all()
    for shipment in shipments:
        shipment.status = ShipmentStatus.PENDING
    row.status = PlanStatus.CANCELLED
    session.commit()
    return _detail(session, _get_plan(session, plan_id))


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_plan(plan_id: uuid.UUID, session: DB) -> None:
    """Descarta un borrador o borra un plan anulado. Uno confirmado hay que anularlo antes."""
    row = _get_plan(session, plan_id, lock=True)
    if row.status is PlanStatus.CONFIRMED:
        raise HTTPException(status.HTTP_409_CONFLICT, "Anulá el plan antes de borrarlo")
    session.delete(row)
    session.commit()


@router.get("/{plan_id}/stops/{stop_id}/{kind}", response_class=FileResponse)
def stop_proof(
    plan_id: uuid.UUID,
    stop_id: uuid.UUID,
    kind: Literal["photo", "signature"],
    session: DB,
    media: Annotated[MediaStore, Depends(get_media_store)],
) -> FileResponse:
    """Foto o firma de una entrega, para verla desde el despacho."""
    stop = session.scalars(
        select(PlanStopRow)
        .join(PlanRouteRow, PlanStopRow.route_id == PlanRouteRow.id)
        .where(PlanStopRow.id == stop_id, PlanRouteRow.plan_id == plan_id)
    ).first()
    relative = (
        None if stop is None else (stop.photo_path if kind == "photo" else stop.signature_path)
    )
    if relative is None or not media.path(relative).is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa entrega no tiene ese archivo")
    return FileResponse(media.path(relative), media_type=media_type(relative))
