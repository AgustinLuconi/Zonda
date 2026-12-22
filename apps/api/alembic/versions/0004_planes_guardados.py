"""Planes guardados, con sus rutas y paradas

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    plan_status = postgresql.ENUM("draft", "confirmed", "cancelled", name="plan_status")
    plan_status.create(op.get_bind(), checkfirst=True)

    op.create_table(
        "plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("status", postgresql.ENUM(name="plan_status", create_type=False), nullable=False),
        sa.Column("engine", sa.String(40), nullable=False),
        sa.Column("total_distance_m", sa.Integer(), nullable=False),
        sa.Column("total_duration_s", sa.Integer(), nullable=False),
        sa.Column(
            "unassigned_ids", postgresql.ARRAY(postgresql.UUID(as_uuid=True)), nullable=False
        ),
        sa.Column(
            "created_by_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_plans_service_date", "plans", ["service_date"])
    op.create_index("ix_plans_status", "plans", ["status"])

    op.create_table(
        "plan_routes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plans.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column(
            "vehicle_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicles.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("distance_m", sa.Integer(), nullable=False),
        sa.Column("duration_s", sa.Integer(), nullable=False),
        sa.Column("start_seconds", sa.Integer(), nullable=False),
        sa.Column("end_seconds", sa.Integer(), nullable=False),
        sa.Column("load_kg", sa.Float(), nullable=False),
        sa.UniqueConstraint("plan_id", "position", name="uq_plan_routes_position"),
    )
    op.create_index("ix_plan_routes_plan_id", "plan_routes", ["plan_id"])
    op.create_index("ix_plan_routes_vehicle_id", "plan_routes", ["vehicle_id"])

    op.create_table(
        "plan_stops",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "route_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plan_routes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column(
            "shipment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("shipments.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("arrival_seconds", sa.Integer(), nullable=False),
        sa.Column("load_after_kg", sa.Float(), nullable=False),
        sa.UniqueConstraint("route_id", "sequence", name="uq_plan_stops_sequence"),
    )
    op.create_index("ix_plan_stops_route_id", "plan_stops", ["route_id"])
    op.create_index("ix_plan_stops_shipment_id", "plan_stops", ["shipment_id"])


def downgrade() -> None:
    op.drop_table("plan_stops")
    op.drop_table("plan_routes")
    op.drop_table("plans")
    postgresql.ENUM(name="plan_status").drop(op.get_bind(), checkfirst=True)
