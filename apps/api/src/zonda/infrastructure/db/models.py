"""Tablas de la base de datos (PostgreSQL + PostGIS)."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from zonda.domain.users import Role


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


def _uuid() -> uuid.UUID:
    return uuid.uuid4()


POINT = Geography(geometry_type="POINT", srid=4326, spatial_index=True)


class DepotRow(TimestampMixin, Base):
    __tablename__ = "depots"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str | None] = mapped_column(String(255))
    location: Mapped[object] = mapped_column(POINT, nullable=False)

    vehicles: Mapped[list[VehicleRow]] = relationship(back_populates="depot")


class VehicleRow(TimestampMixin, Base):
    __tablename__ = "vehicles"
    __table_args__ = (
        CheckConstraint("capacity_kg > 0", name="ck_vehicles_capacity_positive"),
        CheckConstraint("shift_end > shift_start", name="ck_vehicles_shift"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    plate: Mapped[str | None] = mapped_column(String(20), unique=True)
    depot_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("depots.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    capacity_kg: Mapped[float] = mapped_column(Float, nullable=False)
    shift_start: Mapped[int] = mapped_column(Integer, nullable=False, default=8 * 3600)
    shift_end: Mapped[int] = mapped_column(Integer, nullable=False, default=18 * 3600)
    skills: Mapped[list[str]] = mapped_column(ARRAY(String(40)), nullable=False, default=list)
    # Chofer que maneja este vehículo: ve sus paradas en la vista del chofer.
    driver_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), unique=True
    )

    depot: Mapped[DepotRow] = relationship(back_populates="vehicles")


class ShipmentStatus(enum.StrEnum):
    PENDING = "pending"
    PLANNED = "planned"
    DELIVERED = "delivered"
    FAILED = "failed"
    CANCELLED = "cancelled"


class LocationSource(enum.StrEnum):
    FILE = "file"
    """Coordenadas que vinieron en la planilla o en el pedido."""
    GEOCODED = "geocoded"
    """Calculadas a partir de la dirección: aproximadas, conviene revisarlas."""
    MANUAL = "manual"
    """Ajustadas a mano en el mapa."""


class ShipmentRow(TimestampMixin, Base):
    __tablename__ = "shipments"
    __table_args__ = (
        CheckConstraint("weight_kg >= 0", name="ck_shipments_weight"),
        CheckConstraint(
            "(window_start IS NULL AND window_end IS NULL) OR "
            "(window_start IS NOT NULL AND window_end IS NOT NULL AND window_end >= window_start)",
            name="ck_shipments_window",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    reference: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    recipient_name: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[object] = mapped_column(POINT, nullable=False)
    location_source: Mapped[LocationSource] = mapped_column(
        Enum(
            LocationSource,
            name="location_source",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=LocationSource.FILE,
        server_default=LocationSource.FILE.value,
    )
    weight_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0)
    service_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    window_start: Mapped[int | None] = mapped_column(Integer)
    window_end: Mapped[int | None] = mapped_column(Integer)
    required_skills: Mapped[list[str]] = mapped_column(
        ARRAY(String(40)), nullable=False, default=list
    )
    priority: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[ShipmentStatus] = mapped_column(
        Enum(
            ShipmentStatus, name="shipment_status", values_callable=lambda e: [m.value for m in e]
        ),
        nullable=False,
        default=ShipmentStatus.PENDING,
        index=True,
    )


class UserRow(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    # Se guarda siempre en minúsculas (ver la API), así el login no distingue mayúsculas.
    email: Mapped[str] = mapped_column(String(254), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[Role] = mapped_column(
        Enum(Role, name="user_role", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PlanStatus(enum.StrEnum):
    DRAFT = "draft"
    """Recién calculado: se puede revisar y descartar sin tocar los envíos."""
    CONFIRMED = "confirmed"
    """Confirmado: sus envíos pasan a "planificado"."""
    CANCELLED = "cancelled"
    """Anulado después de confirmarlo: sus envíos vuelven a "pendiente"."""


class PlanRow(TimestampMixin, Base):
    __tablename__ = "plans"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    service_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[PlanStatus] = mapped_column(
        Enum(PlanStatus, name="plan_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=PlanStatus.DRAFT,
        index=True,
    )
    engine: Mapped[str] = mapped_column(String(40), nullable=False)
    total_distance_m: Mapped[int] = mapped_column(Integer, nullable=False)
    total_duration_s: Mapped[int] = mapped_column(Integer, nullable=False)
    # Envíos que el optimizador no pudo asignar (por capacidad, horario, etc.).
    unassigned_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(UUID(as_uuid=True)), nullable=False, default=list
    )
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    routes: Mapped[list[PlanRouteRow]] = relationship(
        back_populates="plan",
        cascade="all, delete-orphan",
        order_by="PlanRouteRow.position",
    )


class PlanRouteRow(Base):
    __tablename__ = "plan_routes"
    __table_args__ = (UniqueConstraint("plan_id", "position", name="uq_plan_routes_position"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vehicles.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    distance_m: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_s: Mapped[int] = mapped_column(Integer, nullable=False)
    start_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    end_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    load_kg: Mapped[float] = mapped_column(Float, nullable=False)
    # Recorrido por calles [[lon, lat], ...] para el mapa; vacío si no hay OSRM.
    geometry: Mapped[list[list[float]] | None] = mapped_column(JSONB)

    plan: Mapped[PlanRow] = relationship(back_populates="routes")
    vehicle: Mapped[VehicleRow] = relationship()
    stops: Mapped[list[PlanStopRow]] = relationship(
        back_populates="route",
        cascade="all, delete-orphan",
        order_by="PlanStopRow.sequence",
    )


class StopStatus(enum.StrEnum):
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"
    """El chofer pasó pero no pudo entregar (no había nadie, dirección mal, etc.)."""


class PlanStopRow(Base):
    __tablename__ = "plan_stops"
    __table_args__ = (UniqueConstraint("route_id", "sequence", name="uq_plan_stops_sequence"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    route_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plan_routes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    shipment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("shipments.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    arrival_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    load_after_kg: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[StopStatus] = mapped_column(
        Enum(StopStatus, name="stop_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=StopStatus.PENDING,
        server_default=StopStatus.PENDING.value,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(String(255))
    # Prueba de entrega: quién recibió y dónde quedaron la foto y la firma (relativo a media_dir).
    received_by: Mapped[str | None] = mapped_column(String(120))
    photo_path: Mapped[str | None] = mapped_column(String(255))
    signature_path: Mapped[str | None] = mapped_column(String(255))

    route: Mapped[PlanRouteRow] = relationship(back_populates="stops")
    shipment: Mapped[ShipmentRow] = relationship()


class JobKind(enum.StrEnum):
    CREATE = "create"
    REOPTIMIZE = "reoptimize"


class JobStatus(enum.StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class PlanJobRow(Base):
    """Un cálculo de plan pendiente o hecho por el proceso de segundo plano."""

    __tablename__ = "plan_jobs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=_uuid)
    kind: Mapped[JobKind] = mapped_column(
        Enum(JobKind, name="job_kind", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
    )
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus, name="job_status", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=JobStatus.QUEUED,
        index=True,
    )
    # Datos del pedido: día, nombre, vehículos y envíos elegidos, o el plan a re-optimizar.
    params: Mapped[dict[str, object]] = mapped_column(JSONB, nullable=False, default=dict)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("plans.id", ondelete="SET NULL"))
    error: Mapped[str | None] = mapped_column(String(500))
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VehiclePositionRow(Base):
    """Última posición que mandó el teléfono del chofer de cada vehículo."""

    __tablename__ = "vehicle_positions"

    vehicle_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("vehicles.id", ondelete="CASCADE"), primary_key=True
    )
    driver_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    location: Mapped[object] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=False
    )
    accuracy_m: Mapped[float | None] = mapped_column(Float)
    heading: Mapped[float | None] = mapped_column(Float)
    speed_mps: Mapped[float | None] = mapped_column(Float)
    # Cuándo la tomó el teléfono (puede llegar tarde si no había señal) y cuándo llegó.
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    vehicle: Mapped[VehicleRow] = relationship()
