"""Vista del chofer: su ruta confirmada del día y el resultado de cada parada."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from zonda.api.auth import CurrentUser, require_roles
from zonda.api.deps import get_media_store
from zonda.api.schemas import (
    DriverDayOut,
    DriverRouteOut,
    DriverStopOut,
    LocationSchema,
    PositionIn,
    StopFailIn,
    TimeWindowSchema,
    seconds_to_clock,
)
from zonda.config import Settings, get_settings
from zonda.domain.models import Location
from zonda.domain.users import Role
from zonda.infrastructure.db.geo import from_point, to_point
from zonda.infrastructure.db.models import (
    PlanRouteRow,
    PlanRow,
    PlanStatus,
    PlanStopRow,
    ShipmentStatus,
    StopStatus,
    VehiclePositionRow,
    VehicleRow,
)
from zonda.infrastructure.db.session import get_session
from zonda.infrastructure.media import InvalidImageError, MediaStore, media_type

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
        received_by=stop.received_by,
        has_photo=stop.photo_path is not None,
        has_signature=stop.signature_path is not None,
        completed_at=stop.completed_at,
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


Media = Annotated[MediaStore, Depends(get_media_store)]
MAX_SIGNATURE_BYTES = 1024 * 1024


def _clear_proof(stop: PlanStopRow, media: MediaStore) -> None:
    media.delete(stop.photo_path)
    media.delete(stop.signature_path)
    stop.photo_path = None
    stop.signature_path = None
    stop.received_by = None


def when(value: datetime | None) -> datetime:
    """Hora que mandó el teléfono, o ahora. Nunca en el futuro; sin zona se toma como UTC."""
    now = datetime.now(UTC)
    if value is None:
        return now
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return min(value, now)


def _finish(
    session: Session,
    stop: PlanStopRow,
    outcome: StopStatus,
    note: str | None,
    completed_at: datetime | None = None,
) -> DriverStopOut:
    stop.status = outcome
    stop.note = note
    stop.completed_at = None if outcome is StopStatus.PENDING else when(completed_at)
    stop.shipment.status = {
        StopStatus.PENDING: ShipmentStatus.PLANNED,
        StopStatus.DELIVERED: ShipmentStatus.DELIVERED,
        StopStatus.FAILED: ShipmentStatus.FAILED,
    }[outcome]
    session.commit()
    session.refresh(stop)
    return _stop_out(stop)


def _read(upload: UploadFile | None, max_bytes: int) -> bytes | None:
    if upload is None:
        return None
    # Se lee un byte de más para saber si se pasa del límite sin cargar archivos enormes.
    data = upload.file.read(max_bytes + 1)
    return data or None


@router.post("/stops/{stop_id}/delivered", response_model=DriverStopOut)
def mark_delivered(
    stop_id: uuid.UUID,
    session: DB,
    user: CurrentUser,
    media: Media,
    settings: Annotated[Settings, Depends(get_settings)],
    received_by: Annotated[str | None, Form(max_length=120)] = None,
    photo: Annotated[UploadFile | None, File(description="Foto de la entrega")] = None,
    signature: Annotated[UploadFile | None, File(description="Firma (PNG)")] = None,
    completed_at: Annotated[
        datetime | None,
        Form(description="Cuándo se marcó en el teléfono, si se manda más tarde sin señal"),
    ] = None,
) -> DriverStopOut:
    """Marca la parada como entregada. Opcional: quién recibió, una foto y la firma.

    Se puede mandar de nuevo sin problema: la última marca reemplaza a la anterior.
    """
    max_photo = settings.max_photo_mb * 1024 * 1024
    photo_bytes = _read(photo, max_photo)
    signature_bytes = _read(signature, MAX_SIGNATURE_BYTES)
    stop = _own_stop(session, stop_id, user.id)

    saved: list[str] = []
    try:
        photo_path = (
            media.save(f"proofs/{stop.id}", photo_bytes, max_photo) if photo_bytes else None
        )
        if photo_path:
            saved.append(photo_path)
        signature_path = (
            media.save(f"proofs/{stop.id}", signature_bytes, MAX_SIGNATURE_BYTES)
            if signature_bytes
            else None
        )
    except InvalidImageError as exc:
        for path in saved:
            media.delete(path)
        session.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc

    _clear_proof(stop, media)
    stop.photo_path = photo_path
    stop.signature_path = signature_path
    stop.received_by = received_by.strip() if received_by and received_by.strip() else None
    return _finish(session, stop, StopStatus.DELIVERED, None, completed_at)


@router.post("/stops/{stop_id}/failed", response_model=DriverStopOut)
def mark_failed(
    stop_id: uuid.UUID, body: StopFailIn, session: DB, user: CurrentUser, media: Media
) -> DriverStopOut:
    stop = _own_stop(session, stop_id, user.id)
    _clear_proof(stop, media)
    return _finish(session, stop, StopStatus.FAILED, body.reason.strip(), body.completed_at)


@router.post("/stops/{stop_id}/reset", response_model=DriverStopOut)
def reset_stop(stop_id: uuid.UUID, session: DB, user: CurrentUser, media: Media) -> DriverStopOut:
    """Deshace una marca hecha por error: la parada vuelve a pendiente y se borran foto y firma."""
    stop = _own_stop(session, stop_id, user.id)
    _clear_proof(stop, media)
    return _finish(session, stop, StopStatus.PENDING, None)


@router.get("/stops/{stop_id}/{kind}", response_class=FileResponse)
def my_proof(
    stop_id: uuid.UUID,
    kind: Literal["photo", "signature"],
    session: DB,
    user: CurrentUser,
    media: Media,
) -> FileResponse:
    stop = _own_stop(session, stop_id, user.id)
    relative = stop.photo_path if kind == "photo" else stop.signature_path
    session.rollback()  # libera el bloqueo de _own_stop: acá solo se lee
    if relative is None or not media.path(relative).is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Esa entrega no tiene ese archivo")
    return FileResponse(media.path(relative), media_type=media_type(relative))


@router.post("/location", status_code=status.HTTP_204_NO_CONTENT)
def report_location(body: PositionIn, session: DB, user: CurrentUser) -> None:
    """Guarda la posición del teléfono como la última del vehículo del chofer.

    Si llega una posición más vieja que la guardada (por ejemplo, mandada tarde por falta de
    señal), se ignora.
    """
    vehicle = session.scalars(
        select(VehicleRow).where(VehicleRow.driver_id == uuid.UUID(user.id))
    ).first()
    if vehicle is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "No tenés un vehículo asignado")

    recorded = when(body.recorded_at)
    current = session.get(VehiclePositionRow, vehicle.id, with_for_update=True)
    if current is not None and current.recorded_at >= recorded:
        session.rollback()
        return
    point = to_point(Location(lat=body.lat, lon=body.lon))
    if current is None:
        current = VehiclePositionRow(vehicle_id=vehicle.id, location=point)
        session.add(current)
    current.driver_id = uuid.UUID(user.id)
    current.location = point
    current.accuracy_m = body.accuracy_m
    current.heading = body.heading
    current.speed_mps = body.speed_mps
    current.recorded_at = recorded
    current.received_at = datetime.now(UTC)
    session.commit()
