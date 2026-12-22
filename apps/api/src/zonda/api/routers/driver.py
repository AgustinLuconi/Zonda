"""Vista del chofer: su ruta confirmada del día y el resultado de cada parada."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from zonda.api.auth import CurrentUser, require_roles
from zonda.api.schemas import (
    DriverDayOut,
    DriverRouteOut,
    DriverStopOut,
    LocationSchema,
    StopFailIn,
    TimeWindowSchema,
    seconds_to_clock,
)
from zonda.config import Settings, get_settings
from zonda.domain.users import Role
from zonda.infrastructure.db.geo import from_point
from zonda.infrastructure.db.models import (
    PlanRouteRow,
    PlanRow,
    PlanStatus,
    PlanStopRow,
    ShipmentStatus,
    StopStatus,
    VehicleRow,
)
from zonda.infrastructure.db.session import get_session

router = APIRouter(
    prefix="/driver", tags=["chofer"], dependencies=[Depends(require_roles(Role.DRIVER))]
)
DB = Annotated[Session, Depends(get_session)]


def _stop_out(stop: PlanStopRow) -> DriverStopOut:
    shipment = stop.shipment
    window = (
        TimeWindowSchema.from_seconds(shipment.window_start, shipment.window_end)
        if shipment.window_start is not None and shipment.window_end is not None
        else None
    )
    return DriverStopOut(
        id=stop.id,
        sequence=stop.sequence,
        reference=shipment.reference,
        recipient_name=shipment.recipient_name,
        address=shipment.address,
        location=LocationSchema.from_domain(from_point(shipment.location)),
        arrival=seconds_to_clock(stop.arrival_seconds),
        time_window=window,
        weight_kg=shipment.weight_kg,
        status=stop.status.value,
        note=stop.note,
    )


@router.get("/route", response_model=DriverDayOut)
def my_route(
    session: DB,
    user: CurrentUser,
    settings: Annotated[Settings, Depends(get_settings)],
    day: Annotated[date | None, Query(alias="date", description="Por defecto, hoy")] = None,
) -> DriverDayOut:
    """La ruta confirmada del chofer para un día, con sus paradas en orden."""
    service_date = day or datetime.now(ZoneInfo(settings.timezone)).date()
    vehicle = session.scalars(
        select(VehicleRow)
        .where(VehicleRow.driver_id == uuid.UUID(user.id))
        .options(selectinload(VehicleRow.depot))
    ).first()
    if vehicle is None:
        return DriverDayOut(service_date=service_date, vehicle_name=None, route=None)

    route = session.scalars(
        select(PlanRouteRow)
        .join(PlanRow)
        .where(
            PlanRouteRow.vehicle_id == vehicle.id,
            PlanRow.status == PlanStatus.CONFIRMED,
            PlanRow.service_date == service_date,
        )
        .order_by(PlanRow.confirmed_at.desc())
        .options(
            selectinload(PlanRouteRow.plan),
            selectinload(PlanRouteRow.stops).selectinload(PlanStopRow.shipment),
        )
    ).first()
    if route is None:
        return DriverDayOut(service_date=service_date, vehicle_name=vehicle.name, route=None)

    return DriverDayOut(
        service_date=service_date,
        vehicle_name=vehicle.name,
        route=DriverRouteOut(
            plan_name=route.plan.name,
            vehicle_name=vehicle.name,
            depot=LocationSchema.from_domain(from_point(vehicle.depot.location)),
            depot_name=vehicle.depot.name,
            start=seconds_to_clock(route.start_seconds),
            end=seconds_to_clock(route.end_seconds),
            distance_m=route.distance_m,
            geometry=[(lon, lat) for lon, lat in route.geometry] if route.geometry else None,
            stops=[_stop_out(s) for s in route.stops],
        ),
    )


def _own_stop(session: Session, stop_id: uuid.UUID, user_id: str) -> PlanStopRow:
    """Una parada de un plan confirmado del vehículo de este chofer, bloqueada para cambiarla."""
    stop = session.scalars(
        select(PlanStopRow)
        .join(PlanRouteRow, PlanStopRow.route_id == PlanRouteRow.id)
        .join(PlanRow, PlanRouteRow.plan_id == PlanRow.id)
        .join(VehicleRow, PlanRouteRow.vehicle_id == VehicleRow.id)
        .where(
            PlanStopRow.id == stop_id,
            VehicleRow.driver_id == uuid.UUID(user_id),
            PlanRow.status == PlanStatus.CONFIRMED,
        )
        .options(selectinload(PlanStopRow.shipment))
        .with_for_update(of=PlanStopRow)
    ).first()
    if stop is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No existe esa parada en tu ruta")
    return stop


def _finish(
    session: Session, stop: PlanStopRow, outcome: StopStatus, note: str | None
) -> DriverStopOut:
    stop.status = outcome
    stop.note = note
    stop.completed_at = None if outcome is StopStatus.PENDING else datetime.now(UTC)
    stop.shipment.status = {
        StopStatus.PENDING: ShipmentStatus.PLANNED,
        StopStatus.DELIVERED: ShipmentStatus.DELIVERED,
        StopStatus.FAILED: ShipmentStatus.FAILED,
    }[outcome]
    session.commit()
    session.refresh(stop)
    return _stop_out(stop)


@router.post("/stops/{stop_id}/delivered", response_model=DriverStopOut)
def mark_delivered(stop_id: uuid.UUID, session: DB, user: CurrentUser) -> DriverStopOut:
    return _finish(session, _own_stop(session, stop_id, user.id), StopStatus.DELIVERED, None)


@router.post("/stops/{stop_id}/failed", response_model=DriverStopOut)
def mark_failed(
    stop_id: uuid.UUID, body: StopFailIn, session: DB, user: CurrentUser
) -> DriverStopOut:
    stop = _own_stop(session, stop_id, user.id)
    return _finish(session, stop, StopStatus.FAILED, body.reason.strip())


@router.post("/stops/{stop_id}/reset", response_model=DriverStopOut)
def reset_stop(stop_id: uuid.UUID, session: DB, user: CurrentUser) -> DriverStopOut:
    """Deshace una marca hecha por error: la parada vuelve a pendiente."""
    return _finish(session, _own_stop(session, stop_id, user.id), StopStatus.PENDING, None)
