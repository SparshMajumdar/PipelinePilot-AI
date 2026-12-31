"""Create classification_decisions and investigations tables.

Revision ID: 0004_classification_routing
Revises: 0003_error_events
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004_classification_routing"
down_revision: str | None = "0003_error_events"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "classification_decisions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "pipeline_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("pipeline_runs.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("security_finding", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("route", sa.String(length=48), nullable=False),
        sa.Column("routing_reason", sa.Text(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column(
            "evidence_event_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "policy_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_classification_decisions_pipeline_run_id",
        "classification_decisions",
        ["pipeline_run_id"],
    )
    op.create_index("ix_classification_decisions_route", "classification_decisions", ["route"])

    op.create_table(
        "investigations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "pipeline_run_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("pipeline_runs.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "classification_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("classification_decisions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("state", sa.String(length=48), nullable=False, server_default="routed"),
        sa.Column("route", sa.String(length=48), nullable=False),
        sa.Column("category", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("hypothesis", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_investigations_pipeline_run_id", "investigations", ["pipeline_run_id"])
    op.create_index("ix_investigations_state", "investigations", ["state"])
    op.create_index("ix_investigations_route", "investigations", ["route"])


def downgrade() -> None:
    op.drop_index("ix_investigations_route", table_name="investigations")
    op.drop_index("ix_investigations_state", table_name="investigations")
    op.drop_index("ix_investigations_pipeline_run_id", table_name="investigations")
    op.drop_table("investigations")
    op.drop_index("ix_classification_decisions_route", table_name="classification_decisions")
    op.drop_index(
        "ix_classification_decisions_pipeline_run_id", table_name="classification_decisions"
    )
    op.drop_table("classification_decisions")
