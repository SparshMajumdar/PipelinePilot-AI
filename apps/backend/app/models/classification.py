from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.pipeline_run import PipelineRun


class ClassificationDecision(Base):
    __tablename__ = "classification_decisions"
    __table_args__ = (
        Index("ix_classification_decisions_pipeline_run_id", "pipeline_run_id"),
        Index("ix_classification_decisions_route", "route"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pipeline_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pipeline_runs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    security_finding: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    route: Mapped[str] = mapped_column(String(48), nullable=False)
    routing_reason: Mapped[str] = mapped_column(Text, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_event_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    policy_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    pipeline_run: Mapped[PipelineRun] = relationship(
        "PipelineRun", back_populates="classification"
    )
    investigation: Mapped[Investigation | None] = relationship(
        "Investigation",
        back_populates="classification",
        uselist=False,
        cascade="all, delete-orphan",
    )


class Investigation(Base):
    __tablename__ = "investigations"
    __table_args__ = (
        Index("ix_investigations_pipeline_run_id", "pipeline_run_id"),
        Index("ix_investigations_state", "state"),
        Index("ix_investigations_route", "route"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pipeline_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pipeline_runs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    classification_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("classification_decisions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    state: Mapped[str] = mapped_column(String(48), nullable=False, default="pending")
    route: Mapped[str] = mapped_column(String(48), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    hypothesis: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Phase 5 agentic investigation fields
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    current_node: Mapped[str | None] = mapped_column(String(64), nullable=True)
    agent_findings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    evidence_references: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    root_cause_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    affected_files: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    proposed_changes: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    validation_recommendations: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    risks: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    model_provider: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(32), nullable=True)
    execution_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    checkpoint_state: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    pipeline_run: Mapped[PipelineRun] = relationship(
        "PipelineRun", back_populates="investigation"
    )
    classification: Mapped[ClassificationDecision] = relationship(
        "ClassificationDecision", back_populates="investigation"
    )
    steps: Mapped[list[InvestigationStep]] = relationship(
        "InvestigationStep",
        back_populates="investigation",
        cascade="all, delete-orphan",
        order_by="InvestigationStep.step_order",
    )


class InvestigationStep(Base):
    __tablename__ = "investigation_steps"
    __table_args__ = (
        Index("ix_investigation_steps_investigation_id", "investigation_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    investigation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investigations.id", ondelete="CASCADE"),
        nullable=False,
    )
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    agent_name: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    findings: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    evidence_refs: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    investigation: Mapped[Investigation] = relationship(
        "Investigation", back_populates="steps"
    )
