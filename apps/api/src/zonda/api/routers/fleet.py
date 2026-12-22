"""ABM de depósitos y vehículos."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from zonda.api.auth import AdminOnly, Staff
from zonda.api.schemas import (
    DepotIn,
    DepotOut,
    LocationSchema,
    TimeWindowSchema,
    VehicleDriverUpdate,
    VehicleIn,
    VehicleOut,
)
from zonda.domain.users import Role
from zonda.infrastructure.db.geo import from_point, to_point
from zonda.infrastructure.db.models import DepotRow, UserRow, VehicleRow
from zonda.infrastructure.db.session import get_session

# Leer la flota: administradores y despachantes. Modificarla: solo administradores.
router = APIRouter(tags=["flota"], dependencies=[Staff])
DB = Annotated[Session, Depends(get_session)]


def _depot_out(row: DepotRow) -> DepotOut:
    return DepotOut(
        id=row.id,
        name=row.name,
        address=row.address,
        location=LocationSchema.from_domain(from_point(row.location)),
    )


def _vehicle_out(row: VehicleRow) -> VehicleOut:
    return VehicleOut(
        id=row.id,
        name=row.name,
        plate=row.plate,
        depot_id=row.depot_id,
        capacity_kg=row.capacity_kg,
        shift=TimeWindowSchema.from_seconds(row.shift_start, row.shift_end),
        skills=list(row.skills),
        driver_id=row.driver_id,
    )


def _get_or_404[T](session: Session, model: type[T], item_id: uuid.UUID, what: str) -> T:
    row = session.get(model, item_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{what} no encontrado")
    return row


# ---------- Depósitos ----------


@router.get("/depots", response_model=list[DepotOut])
def list_depots(session: DB) -> list[DepotOut]:
    return [_depot_out(r) for r in session.scalars(select(DepotRow).order_by(DepotRow.name))]


@router.post(
    "/depots",
    response_model=DepotOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[AdminOnly],
)
def create_depot(body: DepotIn, session: DB) -> DepotOut:
    row = DepotRow(
        name=body.name, address=body.address, location=to_point(body.location.to_domain())
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return _depot_out(row)


@router.get("/depots/{depot_id}", response_model=DepotOut)
def get_depot(depot_id: uuid.UUID, session: DB) -> DepotOut:
    return _depot_out(_get_or_404(session, DepotRow, depot_id, "Depósito"))


@router.delete(
    "/depots/{depot_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[AdminOnly]
)
def delete_depot(depot_id: uuid.UUID, session: DB) -> None:
    row = _get_or_404(session, DepotRow, depot_id, "Depósito")
    session.delete(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "El depósito tiene vehículos asignados"
        ) from exc


# ---------- Vehículos ----------


@router.get("/vehicles", response_model=list[VehicleOut])
def list_vehicles(session: DB) -> list[VehicleOut]:
    return [_vehicle_out(r) for r in session.scalars(select(VehicleRow).order_by(VehicleRow.name))]


@router.post(
    "/vehicles",
    response_model=VehicleOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[AdminOnly],
)
def create_vehicle(body: VehicleIn, session: DB) -> VehicleOut:
    _get_or_404(session, DepotRow, body.depot_id, "Depósito")
    shift = body.shift.to_domain()
    row = VehicleRow(
        name=body.name,
        plate=body.plate,
        depot_id=body.depot_id,
        capacity_kg=body.capacity_kg,
        shift_start=shift.start,
        shift_end=shift.end,
        skills=body.skills,
    )
    session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ya existe un vehículo con esa patente"
        ) from exc
    session.refresh(row)
    return _vehicle_out(row)


@router.get("/vehicles/{vehicle_id}", response_model=VehicleOut)
def get_vehicle(vehicle_id: uuid.UUID, session: DB) -> VehicleOut:
    return _vehicle_out(_get_or_404(session, VehicleRow, vehicle_id, "Vehículo"))


@router.delete(
    "/vehicles/{vehicle_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[AdminOnly]
)
def delete_vehicle(vehicle_id: uuid.UUID, session: DB) -> None:
    session.delete(_get_or_404(session, VehicleRow, vehicle_id, "Vehículo"))
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "El vehículo está en planes guardados: borrá esos planes antes",
        ) from exc


@router.put("/vehicles/{vehicle_id}/driver", response_model=VehicleOut, dependencies=[AdminOnly])
def set_vehicle_driver(vehicle_id: uuid.UUID, body: VehicleDriverUpdate, session: DB) -> VehicleOut:
    """Asigna el chofer de un vehículo. Cada chofer maneja un solo vehículo."""
    row = _get_or_404(session, VehicleRow, vehicle_id, "Vehículo")
    if body.driver_id is not None:
        driver = session.get(UserRow, body.driver_id)
        if driver is None or driver.role is not Role.DRIVER:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, "Ese usuario no es un chofer"
            )
        other = session.scalars(
            select(VehicleRow).where(
                VehicleRow.driver_id == body.driver_id, VehicleRow.id != vehicle_id
            )
        ).first()
        if other is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, f"Ese chofer ya maneja {other.name}")
    row.driver_id = body.driver_id
    session.commit()
    session.refresh(row)
    return _vehicle_out(row)
