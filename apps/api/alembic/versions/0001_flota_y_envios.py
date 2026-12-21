"""Depósitos, vehículos y envíos

Revision ID: 0001
Revises:
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POINT = geoalchemy2.types.Geography(geometry_type="POINT", srid=4326, spatial_index=False)


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")

    op.create_table(
        "depots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("address", sa.String(255)),
        sa.Column("location", POINT, nullable=False),
        *_timestamps(),
    )
    op.create_index("idx_depots_location", "depots", ["location"], postgresql_using="gist")

    op.create_table(
        "vehicles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("plate", sa.String(20), unique=True),
        sa.Column(
            "depot_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("depots.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("capacity_kg", sa.Float, nullable=False),
        sa.Column("shift_start", sa.Integer, nullable=False),
        sa.Column("shift_end", sa.Integer, nullable=False),
        sa.Column("skills", postgresql.ARRAY(sa.String(40)), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("capacity_kg > 0", name="ck_vehicles_capacity_positive"),
        sa.CheckConstraint("shift_end > shift_start", name="ck_vehicles_shift"),
    )
    op.create_index("ix_vehicles_depot_id", "vehicles", ["depot_id"])

    shipment_status = postgresql.ENUM(
        "pending", "planned", "delivered", "failed", "cancelled", name="shipment_status"
    )
    shipment_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "shipments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("reference", sa.String(60), nullable=False, unique=True),
        sa.Column("recipient_name", sa.String(120), nullable=False),
        sa.Column("address", sa.String(255), nullable=False),
        sa.Column("location", POINT, nullable=False),
        sa.Column("weight_kg", sa.Float, nullable=False),
        sa.Column("service_seconds", sa.Integer, nullable=False),
        sa.Column("window_start", sa.Integer),
        sa.Column("window_end", sa.Integer),
        sa.Column("required_skills", postgresql.ARRAY(sa.String(40)), nullable=False),
        sa.Column("priority", sa.Integer, nullable=False),
        sa.Column(
            "status",
            postgresql.ENUM(name="shipment_status", create_type=False),
            nullable=False,
        ),
        *_timestamps(),
        sa.CheckConstraint("weight_kg >= 0", name="ck_shipments_weight"),
        sa.CheckConstraint(
            "(window_start IS NULL AND window_end IS NULL) OR "
            "(window_start IS NOT NULL AND window_end IS NOT NULL AND window_end >= window_start)",
            name="ck_shipments_window",
        ),
    )
    op.create_index("ix_shipments_status", "shipments", ["status"])
    op.create_index("idx_shipments_location", "shipments", ["location"], postgresql_using="gist")


def downgrade() -> None:
    op.drop_table("shipments")
    postgresql.ENUM(name="shipment_status").drop(op.get_bind(), checkfirst=True)
    op.drop_table("vehicles")
    op.drop_table("depots")
