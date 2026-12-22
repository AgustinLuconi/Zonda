from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from zonda.api.auth import Staff
from zonda.api.csv_import import MAX_BYTES, TEMPLATE, CsvFormatError, parse_shipments_csv
from zonda.api.deps import get_geocoder
from zonda.api.schemas import (
    ImportResult,
    ImportRowError,
    LocationSchema,
    LocationUpdate,
    ShipmentIn,
    ShipmentOut,
    TimeWindowSchema,
)
from zonda.domain.geocoding import GeocodeQuery, Geocoder, GeocodingError, MatchStatus
from zonda.domain.models import Location
from zonda.infrastructure.db.geo import from_point, to_point
from zonda.infrastructure.db.models import LocationSource, ShipmentRow, ShipmentStatus
from zonda.infrastructure.db.session import get_session

router = APIRouter(prefix="/shipments", tags=["envíos"], dependencies=[Staff])
DB = Annotated[Session, Depends(get_session)]
GeocoderDep = Annotated[Geocoder, Depends(get_geocoder)]

MATCH_MESSAGES = {
    MatchStatus.NOT_FOUND: "No encontramos la dirección: revisala o agregá lat y lon",
    MatchStatus.AMBIGUOUS: (
        "Hay más de un lugar con esa dirección: agregá la altura o cargá lat y lon"
    ),
    MatchStatus.NO_POSITION: (
        "La calle existe, pero el mapa no tiene ubicada esa altura: "
        "revisá la altura o cargá lat y lon"
    ),
    MatchStatus.NEEDS_AREA: (
        "Falta el departamento: agregalo después de una coma "
        "(por ejemplo «San Martín 1150, Godoy Cruz») o cargá lat y lon"
    ),
}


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
        location_source=row.location_source.value,
        weight_kg=row.weight_kg,
        service_seconds=row.service_seconds,
        time_window=window,
        required_skills=list(row.required_skills),
        priority=row.priority,
        status=row.status.value,
    )


def _geocode(geocoder: Geocoder, shipments: list[ShipmentIn]) -> list[Location | str]:
    """Ubica los envíos que no traen coordenadas.

    Devuelve, por envío, su ubicación o el motivo por el que no se pudo ubicar.
    """
    pending = [i for i, s in enumerate(shipments) if s.location is None]
    found: list[Location | str] = [s.location.to_domain() if s.location else "" for s in shipments]
    if not pending:
        return found
    queries = [
        GeocodeQuery(address=shipments[i].address, province=shipments[i].province) for i in pending
    ]
    try:
        results = geocoder.geocode_many(queries)
    except GeocodingError as exc:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "El servicio de direcciones no responde. Probá en un rato o agregá lat y lon.",
        ) from exc
    for i, match in zip(pending, results, strict=True):
        found[i] = match.result.location if match.result else MATCH_MESSAGES[match.status]
    return found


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


def _new_row(body: ShipmentIn, location: Location) -> ShipmentRow:
    window = body.time_window.to_domain() if body.time_window else None
    return ShipmentRow(
        reference=body.reference,
        recipient_name=body.recipient_name,
        address=body.address,
        location=to_point(location),
        location_source=LocationSource.FILE if body.location else LocationSource.GEOCODED,
        weight_kg=body.weight_kg,
        service_seconds=body.service_seconds,
        window_start=window.start if window else None,
        window_end=window.end if window else None,
        required_skills=body.required_skills,
        priority=body.priority,
    )


@router.post("", response_model=ShipmentOut, status_code=status.HTTP_201_CREATED)
def create_shipment(body: ShipmentIn, session: DB, geocoder: GeocoderDep) -> ShipmentOut:
    """Crea un envío. Sin ``location``, la ubica a partir de la dirección."""
    location = _geocode(geocoder, [body])[0]
    if isinstance(location, str):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, location)
    row = _new_row(body, location)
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


@router.get("/import/template", response_class=Response)
def import_template() -> Response:
    """Planilla de ejemplo con las columnas que acepta la importación."""
    return Response(
        content=TEMPLATE.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="zonda-envios.csv"'},
    )


@router.post("/import", response_model=ImportResult)
async def import_shipments(
    session: DB,
    geocoder: GeocoderDep,
    file: Annotated[UploadFile, File(description="CSV con los envíos")],
    dry_run: Annotated[bool, Query(description="Solo validar, sin guardar")] = False,
) -> ImportResult:
    """Importa envíos desde un CSV. Si alguna fila tiene errores no se guarda ninguna.

    Las filas sin lat y lon se ubican a partir de la dirección (también al validar).
    """
    content = await file.read(MAX_BYTES + 1)
    try:
        parsed = parse_shipments_csv(content)
    except CsvFormatError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc

    errors = [ImportRowError(row=e.row, field=e.field, message=e.message) for e in parsed.errors]
    references = [s.reference for _, s in parsed.shipments]
    existing = set(
        session.scalars(select(ShipmentRow.reference).where(ShipmentRow.reference.in_(references)))
    )
    candidates = []
    for line, shipment in parsed.shipments:
        if shipment.reference in existing:
            errors.append(
                ImportRowError(
                    row=line, field="referencia", message="Ya existe un envío con esa referencia"
                )
            )
        else:
            candidates.append((line, shipment))

    locations = _geocode(geocoder, [s for _, s in candidates])
    ready: list[tuple[ShipmentIn, Location]] = []
    geocoded = 0
    for (line, shipment), location in zip(candidates, locations, strict=True):
        if isinstance(location, str):
            errors.append(ImportRowError(row=line, field="direccion", message=location))
            continue
        if shipment.location is None:
            geocoded += 1
        ready.append((shipment, location))
    errors.sort(key=lambda e: e.row)

    created = 0
    if not dry_run and not errors:
        session.add_all(_new_row(s, loc) for s, loc in ready)
        session.commit()
        created = len(ready)

    return ImportResult(
        dry_run=dry_run,
        total_rows=parsed.total_rows,
        valid_rows=len(ready),
        created=created,
        geocoded=geocoded,
        errors=errors,
    )


@router.get("/{shipment_id}", response_model=ShipmentOut)
def get_shipment(shipment_id: uuid.UUID, session: DB) -> ShipmentOut:
    row = session.get(ShipmentRow, shipment_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Envío no encontrado")
    return _out(row)


@router.put("/{shipment_id}/location", response_model=ShipmentOut)
def update_location(shipment_id: uuid.UUID, body: LocationUpdate, session: DB) -> ShipmentOut:
    """Corrige la ubicación de un envío, por ejemplo moviendo el punto en el mapa."""
    row = session.get(ShipmentRow, shipment_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Envío no encontrado")
    row.location = to_point(body.location.to_domain())
    row.location_source = LocationSource.MANUAL
    session.commit()
    session.refresh(row)
    return _out(row)
