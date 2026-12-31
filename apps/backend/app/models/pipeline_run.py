from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.classification import ClassificationDecision, Investigation
    from app.models.error_event import ErrorEvent
    from app.models.pipeline_job import PipelineJob


class PipelineRun(Base):
    __tablename__ = "pipeline_runs"
    __table_args__ = (
        Index("ix_pipeline_runs_created_at", "created_at"),
        Index("ix_pipeline_runs_workflow_run_id", "workflow_run_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    delivery_id: Mapped[str] = mapped_column(
        String(100),
        ForeignKey("webhook_deliveries.delivery_id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    repository_full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    workflow_run_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    workflow_name: Mapped[str] = mapped_column(String(255), nullable=False)
    run_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    head_branch: Mapped[str] = mapped_column(String(255), nullable=False)
    head_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    conclusion: Mapped[str | None] = mapped_column(String(40), nullable=True)
    html_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    log_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    log_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    loki_pushed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    jobs_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_jobs_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    jobs: Mapped[list[PipelineJob]] = relationship(
        "PipelineJob",
        back_populates="pipeline_run",
        cascade="all, delete-orphan",
        order_by="PipelineJob.github_job_id",
    )
    error_events: Mapped[list[ErrorEvent]] = relationship(
        "ErrorEvent",
        back_populates="pipeline_run",
        cascade="all, delete-orphan",
        order_by="ErrorEvent.created_at",
    )
    classification: Mapped[ClassificationDecision | None] = relationship(
        "ClassificationDecision",
        back_populates="pipeline_run",
        uselist=False,
        cascade="all, delete-orphan",
    )
    investigation: Mapped[Investigation | None] = relationship(
        "Investigation",
        back_populates="pipeline_run",
        uselist=False,
        cascade="all, delete-orphan",
    )
