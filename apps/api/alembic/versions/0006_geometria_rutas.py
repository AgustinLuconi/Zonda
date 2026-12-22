"""Recorrido por calles de cada ruta

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("plan_routes", sa.Column("geometry", postgresql.JSONB()))


def downgrade() -> None:
    op.drop_column("plan_routes", "geometry")
