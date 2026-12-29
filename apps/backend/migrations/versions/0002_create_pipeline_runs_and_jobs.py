"""Create pipeline_runs and pipeline_jobs tables.

Revision ID: 0002_pipeline_runs_and_jobs
Revises: 0001_webhook_inbox
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_pipeline_runs_and_jobs"
down_revision: str | None = "0001_webhook_inbox"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "pipeline_runs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "delivery_id",
            sa.String(length=100),
            sa.ForeignKey("webhook_deliveries.delivery_id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("repository_full_name", sa.String(length=255), nullable=False),
        sa.Column("workflow_run_id", sa.BigInteger(), nullable=False),
        sa.Column("workflow_name", sa.String(length=255), nullable=False),
        sa.Column("run_number", sa.BigInteger(), nullable=True),
        sa.Column("head_branch", sa.String(length=255), nullable=False),
        sa.Column("head_sha", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("conclusion", sa.String(length=40), nullable=True),
        sa.Column("html_url", sa.String(length=2048), nullable=False),
        sa.Column("log_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("log_error", sa.Text(), nullable=True),
        sa.Column("loki_pushed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("jobs_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("failed_jobs_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_pipeline_runs_created_at", "pipeline_runs", ["created_at"])
    op.create_index("ix_pipeline_runs_workflow_run_id", "pipeline_runs", ["workflow_run_id"])

    op.create_table(
        "pipeline_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "pipeline_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("pipeline_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("github_job_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("conclusion", sa.String(length=40), nullable=True),
        sa.Column("html_url", sa.String(length=2048), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "steps_summary",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("log_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("log_excerpt", sa.Text(), nullable=True),
        sa.Column("loki_stream_label", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("pipeline_run_id", "github_job_id", name="uq_pipeline_jobs_run_github_job"),
    )
    op.create_index("ix_pipeline_jobs_pipeline_run_id", "pipeline_jobs", ["pipeline_run_id"])


def downgrade() -> None:
    op.drop_index("ix_pipeline_jobs_pipeline_run_id", table_name="pipeline_jobs")
    op.drop_table("pipeline_jobs")
    op.drop_index("ix_pipeline_runs_workflow_run_id", table_name="pipeline_runs")
    op.drop_index("ix_pipeline_runs_created_at", table_name="pipeline_runs")
    op.drop_table("pipeline_runs")
