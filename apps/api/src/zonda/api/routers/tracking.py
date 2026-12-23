"""Ubicación en vivo de la flota para el despacho."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from zonda.api.auth import Staff
from zonda.api.schemas import LocationSchema, VehiclePositionOut
from zonda.infrastructure.db.geo import from_point
from zonda.infrastructure.db.models import UserRow, VehiclePositionRow
from zonda.infrastructure.db.session import get_session

router = APIRouter(prefix="/tracking", tags=["ubicación"], dependencies=[Staff])
DB = Annotated[Session, Depends(get_session)]


@router.get("/positions", response_model=list[VehiclePositionOut])
def positions(
    session: DB,
    max_age_minutes: Annotated[
        int, Query(ge=1, le=7 * 24 * 60, description="Solo posiciones más nuevas que esto")
    ] = 12 * 60,
) -> list[VehiclePositionOut]:
    """Última posición conocida de cada vehículo cuyo chofer tiene la app abierta."""
    since = datetime.now(UTC) - timedelta(minutes=max_age_minutes)
    rows = session.scalars(
        select(VehiclePositionRow)
        .where(VehiclePositionRow.recorded_at >= since)
        .options(selectinload(VehiclePositionRow.vehicle))
        .order_by(VehiclePositionRow.recorded_at.desc())
    ).all()
    driver_ids = {row.driver_id for row in rows if row.driver_id is not None}
    names: dict[uuid.UUID, str] = {}
    if driver_ids:
        users = session.scalars(select(UserRow).where(UserRow.id.in_(driver_ids))).all()
        names = {u.id: u.full_name for u in users}
    return [
        VehiclePositionOut(
            vehicle_id=row.vehicle_id,
            vehicle_name=row.vehicle.name,
            driver_name=names.get(row.driver_id) if row.driver_id else None,
            location=LocationSchema.from_domain(from_point(row.location)),
            accuracy_m=row.accuracy_m,
            heading=row.heading,
            speed_mps=row.speed_mps,
            recorded_at=row.recorded_at,
        )
        for row in rows
    ]
