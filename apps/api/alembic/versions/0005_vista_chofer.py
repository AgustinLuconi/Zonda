"""Chofer de cada vehículo y resultado de cada parada

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "vehicles",
        sa.Column(
            "driver_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
    )
    op.create_unique_constraint("uq_vehicles_driver_id", "vehicles", ["driver_id"])

    stop_status = postgresql.ENUM("pending", "delivered", "failed", name="stop_status")
    stop_status.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "plan_stops",
        sa.Column(
            "status",
            postgresql.ENUM(name="stop_status", create_type=False),
            nullable=False,
            server_default="pending",
        ),
    )
    op.add_column("plan_stops", sa.Column("completed_at", sa.DateTime(timezone=True)))
    op.add_column("plan_stops", sa.Column("note", sa.String(255)))


def downgrade() -> None:
    op.drop_column("plan_stops", "note")
    op.drop_column("plan_stops", "completed_at")
    op.drop_column("plan_stops", "status")
    postgresql.ENUM(name="stop_status").drop(op.get_bind(), checkfirst=True)
    op.drop_constraint("uq_vehicles_driver_id", "vehicles", type_="unique")
    op.drop_column("vehicles", "driver_id")
