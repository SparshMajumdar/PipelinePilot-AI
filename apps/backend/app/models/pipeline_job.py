from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base

if TYPE_CHECKING:
    from app.models.error_event import ErrorEvent
    from app.models.pipeline_run import PipelineRun


class PipelineJob(Base):
    __tablename__ = "pipeline_jobs"
    __table_args__ = (
        Index("ix_pipeline_jobs_pipeline_run_id", "pipeline_run_id"),
        UniqueConstraint("pipeline_run_id", "github_job_id", name="uq_pipeline_jobs_run_github_job"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    pipeline_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("pipeline_runs.id", ondelete="CASCADE"),
        nullable=False,
    )
    github_job_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    conclusion: Mapped[str | None] = mapped_column(String(40), nullable=True)
    html_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    steps_summary: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False, default=list)
    log_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    log_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    loki_stream_label: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    pipeline_run: Mapped[PipelineRun] = relationship("PipelineRun", back_populates="jobs")
    error_events: Mapped[list[ErrorEvent]] = relationship(
        "ErrorEvent",
        back_populates="pipeline_job",
        cascade="all, delete-orphan",
        order_by="ErrorEvent.created_at",
    )
