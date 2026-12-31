"""Create error_events table for structured failure extraction.

Revision ID: 0003_error_events
Revises: 0002_pipeline_runs_and_jobs
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_error_events"
down_revision: str | None = "0002_pipeline_runs_and_jobs"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "error_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "pipeline_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("pipeline_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "pipeline_job_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("pipeline_jobs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("severity", sa.String(length=24), nullable=False, server_default="error"),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("failed_step", sa.String(length=255), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column(
            "evidence_lines",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "metadata_tags",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("loki_reference", sa.String(length=512), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_error_events_pipeline_run_id", "error_events", ["pipeline_run_id"])
    op.create_index("ix_error_events_pipeline_job_id", "error_events", ["pipeline_job_id"])
    op.create_index("ix_error_events_category", "error_events", ["category"])
    op.create_index("ix_error_events_fingerprint", "error_events", ["fingerprint"])


def downgrade() -> None:
    op.drop_index("ix_error_events_fingerprint", table_name="error_events")
    op.drop_index("ix_error_events_category", table_name="error_events")
    op.drop_index("ix_error_events_pipeline_job_id", table_name="error_events")
    op.drop_index("ix_error_events_pipeline_run_id", table_name="error_events")
    op.drop_table("error_events")
