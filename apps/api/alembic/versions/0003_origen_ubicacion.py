"""Origen de la ubicación de cada envío

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    location_source = postgresql.ENUM("file", "geocoded", "manual", name="location_source")
    location_source.create(op.get_bind(), checkfirst=True)
    op.add_column(
        "shipments",
        sa.Column(
            "location_source",
            postgresql.ENUM(name="location_source", create_type=False),
            nullable=False,
            server_default="file",
        ),
    )


def downgrade() -> None:
    op.drop_column("shipments", "location_source")
    postgresql.ENUM(name="location_source").drop(op.get_bind(), checkfirst=True)
