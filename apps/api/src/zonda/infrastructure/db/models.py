"""Tablas de la base de datos (PostgreSQL + PostGIS)."""

from __future__ import annotations

import enum
import uuid
from datetime import datetime

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, UUID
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
