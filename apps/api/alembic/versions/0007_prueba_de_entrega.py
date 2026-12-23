"""Prueba de entrega: quién recibió, foto y firma

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("plan_stops", sa.Column("received_by", sa.String(120)))
    op.add_column("plan_stops", sa.Column("photo_path", sa.String(255)))
    op.add_column("plan_stops", sa.Column("signature_path", sa.String(255)))


def downgrade() -> None:
    op.drop_column("plan_stops", "signature_path")
    op.drop_column("plan_stops", "photo_path")
    op.drop_column("plan_stops", "received_by")
