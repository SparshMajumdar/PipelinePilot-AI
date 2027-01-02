"""Extend investigations and add investigation_steps for Phase 5.

Revision ID: 0005_investigation_engine
Revises: 0004_classification_routing
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_investigation_engine"
down_revision: str | None = "0004_classification_routing"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "investigations",
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
    )
    op.add_column(
        "investigations",
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default=sa.text("2")),
    )
    op.add_column(
        "investigations",
        sa.Column("current_node", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "investigations",
        sa.Column(
            "agent_findings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )
    op.add_column(
        "investigations",
        sa.Column(
            "evidence_references",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column("investigations", sa.Column("root_cause", sa.Text(), nullable=True))
    op.add_column("investigations", sa.Column("root_cause_confidence", sa.Float(), nullable=True))
    op.add_column(
        "investigations",
        sa.Column("is_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "investigations",
        sa.Column(
            "affected_files",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "investigations",
        sa.Column(
            "proposed_changes",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column("investigations", sa.Column("explanation", sa.Text(), nullable=True))
    op.add_column(
        "investigations",
        sa.Column(
            "validation_recommendations",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "investigations",
        sa.Column(
            "risks",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )
    op.add_column(
        "investigations",
        sa.Column("model_provider", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "investigations",
        sa.Column("model_name", sa.String(length=128), nullable=True),
    )
    op.add_column(
        "investigations",
        sa.Column("prompt_version", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "investigations",
        sa.Column("execution_duration_ms", sa.Integer(), nullable=True),
    )
    op.add_column("investigations", sa.Column("error_message", sa.Text(), nullable=True))
    op.add_column(
        "investigations",
        sa.Column(
            "checkpoint_state",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
    )

    op.create_table(
        "investigation_steps",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "investigation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("agent_name", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column(
            "findings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column(
            "evidence_refs",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_investigation_steps_investigation_id",
        "investigation_steps",
        ["investigation_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_investigation_steps_investigation_id", table_name="investigation_steps")
    op.drop_table("investigation_steps")
    for col in (
        "checkpoint_state",
        "error_message",
        "execution_duration_ms",
        "prompt_version",
        "model_name",
        "model_provider",
        "risks",
        "validation_recommendations",
        "explanation",
        "proposed_changes",
        "affected_files",
        "is_confirmed",
        "root_cause_confidence",
        "root_cause",
        "evidence_references",
        "agent_findings",
        "current_node",
        "max_retries",
        "retry_count",
    ):
        op.drop_column("investigations", col)
