"""Cola de trabajos de planificación (cálculo en segundo plano)

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    postgresql.ENUM("create", "reoptimize", name="job_kind").create(op.get_bind(), checkfirst=True)
    postgresql.ENUM("queued", "running", "done", "failed", name="job_status").create(
        op.get_bind(), checkfirst=True
    )
    op.create_table(
        "plan_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("kind", postgresql.ENUM(name="job_kind", create_type=False), nullable=False),
        sa.Column("status", postgresql.ENUM(name="job_status", create_type=False), nullable=False),
        sa.Column("params", postgresql.JSONB(), nullable=False),
        sa.Column(
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("plans.id", ondelete="SET NULL"),
        ),
        sa.Column("error", sa.String(500)),
        sa.Column(
            "created_by_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("started_at", sa.DateTime(timezone=True)),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
    )
    op.create_index("ix_plan_jobs_status", "plan_jobs", ["status"])


def downgrade() -> None:
    op.drop_table("plan_jobs")
    postgresql.ENUM(name="job_status").drop(op.get_bind(), checkfirst=True)
    postgresql.ENUM(name="job_kind").drop(op.get_bind(), checkfirst=True)
