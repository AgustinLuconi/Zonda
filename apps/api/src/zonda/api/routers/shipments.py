from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from zonda.api.auth import Staff
from zonda.api.schemas import LocationSchema, ShipmentIn, ShipmentOut, TimeWindowSchema
from zonda.infrastructure.db.geo import from_point, to_point
from zonda.infrastructure.db.models import ShipmentRow, ShipmentStatus
from zonda.infrastructure.db.session import get_session

router = APIRouter(prefix="/shipments", tags=["envíos"], dependencies=[Staff])
DB = Annotated[Session, Depends(get_session)]


def _out(row: ShipmentRow) -> ShipmentOut:
    window = (
        TimeWindowSchema.from_seconds(row.window_start, row.window_end)
        if row.window_start is not None and row.window_end is not None
        else None
    )
    return ShipmentOut(
        id=row.id,
        reference=row.reference,
        recipient_name=row.recipient_name,
        address=row.address,
        location=LocationSchema.from_domain(from_point(row.location)),
        weight_kg=row.weight_kg,
        service_seconds=row.service_seconds,
        time_window=window,
        required_skills=list(row.required_skills),
        priority=row.priority,
        status=row.status.value,
    )


@router.get("", response_model=list[ShipmentOut])
def list_shipments(
    session: DB,
    status_filter: Annotated[ShipmentStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ShipmentOut]:
    query = select(ShipmentRow).order_by(ShipmentRow.created_at.desc()).limit(limit).offset(offset)
    if status_filter is not None:
        query = query.where(ShipmentRow.status == status_filter)
    return [_out(r) for r in session.scalars(query)]


@router.post("", response_model=ShipmentOut, status_code=status.HTTP_201_CREATED)
def create_shipment(body: ShipmentIn, session: DB) -> ShipmentOut:
    window = body.time_window.to_domain() if body.time_window else None
    row = ShipmentRow(
        reference=body.reference,
        recipient_name=body.recipient_name,
        address=body.address,
        location=to_point(body.location.to_domain()),
        weight_kg=body.weight_kg,
        service_seconds=body.service_seconds,
        window_start=window.start if window else None,
        window_end=window.end if window else None,
        required_skills=body.required_skills,
        priority=body.priority,
    )
    session.add(row)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Ya existe un envío con esa referencia"
        ) from exc
    session.refresh(row)
    return _out(row)


@router.get("/{shipment_id}", response_model=ShipmentOut)
def get_shipment(shipment_id: uuid.UUID, session: DB) -> ShipmentOut:
    row = session.get(ShipmentRow, shipment_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Envío no encontrado")
    return _out(row)
