"""Esquemas de entrada y salida de la API. Las horas viajan como texto "HH:MM"."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from zonda.domain import models as dm
from zonda.domain.users import AuthenticatedUser, Role
from zonda.infrastructure.security import MIN_PASSWORD_LENGTH

_CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$|^24:00$")

MAX_PREVIEW_SHIPMENTS = 500
MAX_PREVIEW_VEHICLES = 50


def clock_to_seconds(value: str) -> int:
    if not _CLOCK.match(value):
        raise ValueError(f"Hora inválida: {value!r}, usá HH:MM")
    hours, minutes = value.split(":")
    return int(hours) * 3600 + int(minutes) * 60


def seconds_to_clock(value: int) -> str:
    minutes = round(value / 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


class LocationSchema(BaseModel):
    lat: Annotated[float, Field(ge=-90, le=90)]
    lon: Annotated[float, Field(ge=-180, le=180)]

    def to_domain(self) -> dm.Location:
        return dm.Location(lat=self.lat, lon=self.lon)

    @classmethod
    def from_domain(cls, loc: dm.Location) -> LocationSchema:
        return cls(lat=loc.lat, lon=loc.lon)


class TimeWindowSchema(BaseModel):
    start: str = Field(examples=["09:00"])
    end: str = Field(examples=["13:00"])

    @field_validator("start", "end")
    @classmethod
    def _valid_clock(cls, v: str) -> str:
        clock_to_seconds(v)
        return v

    @model_validator(mode="after")
    def _ordered(self) -> TimeWindowSchema:
        if clock_to_seconds(self.end) < clock_to_seconds(self.start):
            raise ValueError("La hora de fin tiene que ser posterior a la de inicio")
        return self

    def to_domain(self) -> dm.TimeWindow:
        return dm.TimeWindow(clock_to_seconds(self.start), clock_to_seconds(self.end))

    @classmethod
    def from_seconds(cls, start: int, end: int) -> TimeWindowSchema:
        return cls(start=seconds_to_clock(start), end=seconds_to_clock(end))


Skills = Annotated[list[Annotated[str, Field(min_length=1, max_length=40)]], Field(max_length=20)]
DEFAULT_SHIFT = TimeWindowSchema(start="08:00", end="18:00")


# ---------- Usuarios y autenticación ----------

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
Password = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=128)]


def _normalize_email(value: str) -> str:
    email = value.strip().lower()
    if not _EMAIL.match(email):
        raise ValueError("Email inválido")
    return email


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    role: Role
    is_active: bool

    @classmethod
    def from_user(cls, user: AuthenticatedUser, is_active: bool) -> UserOut:
        return cls(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            is_active=is_active,
        )


class UserCreate(BaseModel):
    email: Annotated[str, Field(max_length=254)]
    full_name: Annotated[str, Field(min_length=1, max_length=120)]
    password: Password
    role: Role

    @field_validator("email")
    @classmethod
    def _valid_email(cls, v: str) -> str:
        return _normalize_email(v)


class UserUpdate(BaseModel):
    full_name: Annotated[str | None, Field(min_length=1, max_length=120)] = None
    role: Role | None = None
    is_active: bool | None = None
    password: Password | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


# ---------- Depósitos ----------


class DepotIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=120)]
    address: Annotated[str | None, Field(max_length=255)] = None
    location: LocationSchema


class DepotOut(DepotIn):
    id: uuid.UUID


# ---------- Vehículos ----------


class VehicleIn(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=120)]
    plate: Annotated[str | None, Field(max_length=20)] = None
    depot_id: uuid.UUID
    capacity_kg: Annotated[float, Field(gt=0, le=60_000)]
    shift: TimeWindowSchema = DEFAULT_SHIFT
    skills: Skills = []


class VehicleOut(VehicleIn):
    id: uuid.UUID
    driver_id: uuid.UUID | None = None


class VehicleDriverUpdate(BaseModel):
    """Chofer del vehículo; null para dejarlo sin chofer."""

    driver_id: uuid.UUID | None


# ---------- Vista del chofer ----------

StopStatusName = Literal["pending", "delivered", "failed"]


class DriverStopOut(BaseModel):
    id: uuid.UUID
    sequence: int
    reference: str
    recipient_name: str
    address: str
    location: LocationSchema
    arrival: str
    time_window: TimeWindowSchema | None
    weight_kg: float
    status: StopStatusName
    note: str | None
    received_by: str | None = None
    has_photo: bool = False
    has_signature: bool = False
    completed_at: datetime | None = None


class DriverRouteOut(BaseModel):
    plan_name: str
    vehicle_name: str
    depot: LocationSchema
    depot_name: str
    start: str
    end: str
    distance_m: int
    geometry: list[tuple[float, float]] | None = None
    stops: list[DriverStopOut]


class DriverDayOut(BaseModel):
    service_date: date
    vehicle_name: str | None = Field(description="Vehículo asignado al chofer, si tiene")
    route: DriverRouteOut | None = Field(description="Ruta confirmada de ese día, si hay")


class StopFailIn(BaseModel):
    reason: Annotated[str, Field(min_length=1, max_length=255)]
    completed_at: datetime | None = Field(
        default=None,
        description="Cuándo se marcó en el teléfono, si se mandó más tarde por falta de señal",
    )


class PositionIn(BaseModel):
    """Posición del teléfono del chofer."""

    lat: Annotated[float, Field(ge=-90, le=90)]
    lon: Annotated[float, Field(ge=-180, le=180)]
    accuracy_m: Annotated[float | None, Field(ge=0)] = None
    heading: Annotated[float | None, Field(ge=0, le=360)] = None
    speed_mps: Annotated[float | None, Field(ge=0)] = None
    recorded_at: datetime | None = Field(
        default=None, description="Cuándo la tomó el teléfono. Por defecto, ahora."
    )


class VehiclePositionOut(BaseModel):
    vehicle_id: uuid.UUID
    vehicle_name: str
    driver_name: str | None
    location: LocationSchema
    accuracy_m: float | None
    heading: float | None
    speed_mps: float | None
    recorded_at: datetime


# ---------- Envíos ----------


class ShipmentIn(BaseModel):
    reference: Annotated[str, Field(min_length=1, max_length=60)]
    recipient_name: Annotated[str, Field(min_length=1, max_length=120)]
    address: Annotated[str, Field(min_length=1, max_length=255)]
    location: LocationSchema | None = Field(
        default=None, description="Si falta, se busca a partir de la dirección"
    )
    province: Annotated[str | None, Field(max_length=60)] = Field(
        default=None, description="Ayuda a ubicar la dirección; no se guarda"
    )
    weight_kg: Annotated[float, Field(ge=0, le=30_000)] = 0
    service_seconds: Annotated[int, Field(ge=0, le=4 * 3600)] = 300
    time_window: TimeWindowSchema | None = None
    required_skills: Skills = []
    priority: Annotated[int, Field(ge=0, le=100)] = 0


class ShipmentOut(BaseModel):
    id: uuid.UUID
    reference: str
    recipient_name: str
    address: str
    location: LocationSchema
    location_source: Literal["file", "geocoded", "manual"]
    weight_kg: float
    service_seconds: int
    time_window: TimeWindowSchema | None
    required_skills: list[str]
    priority: int
    status: str


class LocationUpdate(BaseModel):
    location: LocationSchema


class GeocodeIn(BaseModel):
    address: Annotated[str, Field(min_length=3, max_length=255)]
    province: Annotated[str | None, Field(max_length=60)] = None


class GeocodeOut(BaseModel):
    location: LocationSchema
    normalized_address: str


class ImportRowError(BaseModel):
    row: int = Field(description="Número de fila en el archivo, contando el encabezado como 1")
    field: str | None
    message: str


class ImportResult(BaseModel):
    dry_run: bool
    total_rows: int
    valid_rows: int
    created: int
    geocoded: int = Field(description="Envíos ubicados a partir de la dirección")
    errors: list[ImportRowError]


# ---------- Planificación ----------


class PreviewDepot(BaseModel):
    id: Annotated[str, Field(min_length=1, max_length=60)]
    name: Annotated[str, Field(min_length=1, max_length=120)]
    location: LocationSchema


class PreviewVehicle(BaseModel):
    id: Annotated[str, Field(min_length=1, max_length=60)]
    name: Annotated[str, Field(min_length=1, max_length=120)]
    depot_id: str
    capacity_kg: Annotated[float, Field(gt=0, le=60_000)]
    shift: TimeWindowSchema = DEFAULT_SHIFT
    skills: Skills = []


class PreviewShipment(BaseModel):
    id: Annotated[str, Field(min_length=1, max_length=60)]
    location: LocationSchema
    weight_kg: Annotated[float, Field(ge=0, le=30_000)] = 0
    service_seconds: Annotated[int, Field(ge=0, le=4 * 3600)] = 300
    time_window: TimeWindowSchema | None = None
    required_skills: Skills = []
    priority: Annotated[int, Field(ge=0, le=100)] = 0


class PlanPreviewIn(BaseModel):
    """Planificar sin guardar nada: útil para probar y para la demo del mapa."""

    depots: Annotated[list[PreviewDepot], Field(min_length=1, max_length=20)]
    vehicles: Annotated[list[PreviewVehicle], Field(min_length=1, max_length=MAX_PREVIEW_VEHICLES)]
    shipments: Annotated[list[PreviewShipment], Field(max_length=MAX_PREVIEW_SHIPMENTS)]

    def to_domain(self) -> dm.RoutingProblem:
        return dm.RoutingProblem(
            depots=tuple(
                dm.Depot(id=d.id, name=d.name, location=d.location.to_domain()) for d in self.depots
            ),
            vehicles=tuple(
                dm.Vehicle(
                    id=v.id,
                    name=v.name,
                    depot_id=v.depot_id,
                    capacity_kg=v.capacity_kg,
                    shift=v.shift.to_domain(),
                    skills=frozenset(v.skills),
                )
                for v in self.vehicles
            ),
            shipments=tuple(
                dm.Shipment(
                    id=s.id,
                    location=s.location.to_domain(),
                    weight_kg=s.weight_kg,
                    service_seconds=s.service_seconds,
                    time_window=s.time_window.to_domain() if s.time_window else None,
                    required_skills=frozenset(s.required_skills),
                    priority=s.priority,
                )
                for s in self.shipments
            ),
        )


class PlanJobIn(BaseModel):
    """Pedido de cálculo en segundo plano: armar un plan nuevo o re-optimizar un borrador."""

    kind: Literal["create", "reoptimize"] = "create"
    plan_id: uuid.UUID | None = Field(default=None, description="Solo para reoptimize")
    name: Annotated[str | None, Field(max_length=120)] = None
    service_date: date | None = None
    vehicle_ids: list[uuid.UUID] | None = None
    shipment_ids: list[uuid.UUID] | None = None

    @model_validator(mode="after")
    def _plan_for_reoptimize(self) -> PlanJobIn:
        if self.kind == "reoptimize" and self.plan_id is None:
            raise ValueError("Para re-optimizar hace falta plan_id")
        return self


class PlanJobOut(BaseModel):
    id: uuid.UUID
    kind: Literal["create", "reoptimize"]
    status: Literal["queued", "running", "done", "failed"]
    plan_id: uuid.UUID | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class PlanCreate(BaseModel):
    """Armar un plan con lo guardado. Sin listas, usa todos los vehículos y envíos pendientes."""

    name: Annotated[str | None, Field(max_length=120)] = None
    service_date: date | None = Field(default=None, description="Por defecto, hoy")
    vehicle_ids: list[uuid.UUID] | None = None
    shipment_ids: list[uuid.UUID] | None = None


class StopOut(BaseModel):
    shipment_id: str
    location: LocationSchema
    arrival: str
    load_after_kg: float


class RouteOut(BaseModel):
    vehicle_id: str
    distance_m: int
    duration_s: int
    start: str
    end: str
    load_kg: float
    stops: list[StopOut]


class PlanOut(BaseModel):
    model_config = ConfigDict(json_schema_extra={"description": "Resultado de la planificación"})

    engine: str
    total_distance_m: int
    total_duration_s: int
    routes: list[RouteOut]
    unassigned: list[str]

    @classmethod
    def from_domain(cls, plan: dm.Plan) -> PlanOut:
        return cls(
            engine=plan.engine,
            total_distance_m=plan.total_distance_m,
            total_duration_s=plan.total_duration_s,
            unassigned=list(plan.unassigned),
            routes=[
                RouteOut(
                    vehicle_id=r.vehicle_id,
                    distance_m=r.distance_m,
                    duration_s=r.duration_s,
                    start=seconds_to_clock(r.start_seconds),
                    end=seconds_to_clock(r.end_seconds),
                    load_kg=r.load_kg,
                    stops=[
                        StopOut(
                            shipment_id=s.shipment_id,
                            location=LocationSchema.from_domain(s.location),
                            arrival=seconds_to_clock(s.arrival_seconds),
                            load_after_kg=s.load_after_kg,
                        )
                        for s in r.stops
                    ],
                )
                for r in plan.routes
            ],
        )


# ---------- Planes guardados ----------

PlanStatusName = Literal["draft", "confirmed", "cancelled"]


class SavedStopOut(BaseModel):
    id: uuid.UUID
    sequence: int
    shipment_id: uuid.UUID
    reference: str
    recipient_name: str
    address: str
    location: LocationSchema
    arrival: str
    load_after_kg: float
    status: StopStatusName = "pending"
    note: str | None = None
    received_by: str | None = None
    has_photo: bool = False
    has_signature: bool = False


class SavedRouteOut(BaseModel):
    id: uuid.UUID
    vehicle_id: uuid.UUID
    vehicle_name: str
    depot_id: uuid.UUID
    distance_m: int
    duration_s: int
    start: str
    end: str
    load_kg: float
    stops: list[SavedStopOut]
    warnings: list[str] = Field(
        default_factory=list,
        description="Problemas de la ruta: se pasa de capacidad, llega tarde o vuelve tarde",
    )
    geometry: list[tuple[float, float]] | None = Field(
        default=None, description="Recorrido por calles [lon, lat]; null si no hay OSRM"
    )


class UnassignedOut(BaseModel):
    shipment_id: uuid.UUID
    reference: str


class PlanSummaryOut(BaseModel):
    id: uuid.UUID
    name: str
    service_date: date
    status: PlanStatusName
    engine: str
    total_distance_m: int
    total_duration_s: int
    route_count: int
    stop_count: int
    unassigned_count: int
    created_at: datetime
    confirmed_at: datetime | None


class PlanDetailOut(PlanSummaryOut):
    depots: list[DepotOut]
    routes: list[SavedRouteOut]
    unassigned: list[UnassignedOut]


class RouteAssignment(BaseModel):
    vehicle_id: uuid.UUID
    shipment_ids: Annotated[list[uuid.UUID], Field(min_length=1)]


class PlanRoutesUpdate(BaseModel):
    """Rutas de un borrador armadas a mano. Los envíos que no aparecen quedan sin asignar."""

    routes: list[RouteAssignment]
