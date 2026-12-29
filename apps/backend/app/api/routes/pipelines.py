from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.database.connection import get_db
from app.models import PipelineRun
from app.services.pipeline_ingestion import FAILED_CONCLUSIONS, ingest_pipeline_run

router = APIRouter(tags=["pipelines"])


class PipelineJobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    github_job_id: int
    name: str
    status: str
    conclusion: str | None
    html_url: str
    started_at: datetime | None
    completed_at: datetime | None
    steps_summary: list[dict[str, Any]]
    log_status: str
    log_excerpt: str | None
    loki_stream_label: str | None


class PipelineRunSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    delivery_id: str
    repository_full_name: str
    workflow_run_id: int
    workflow_name: str
    run_number: int | None
    head_branch: str
    head_sha: str
    status: str
    conclusion: str | None
    html_url: str
    log_status: str
    log_error: str | None
    loki_pushed: bool
    jobs_count: int
    failed_jobs_count: int
    created_at: datetime
    updated_at: datetime


class PipelineListResponse(BaseModel):
    items: list[PipelineRunSummaryOut]
    total: int


class PipelineDetailResponse(PipelineRunSummaryOut):
    jobs: list[PipelineJobOut]


class DashboardMetricsResponse(BaseModel):
    total_runs: int
    failed_runs: int
    pending_log_fetches: int
    investigations: int | None = None
    awaiting_review: int | None = None
    github_app_configured: bool
    allowed_repository: str | None


class SyncTriggeredResponse(BaseModel):
    accepted: bool
    pipeline_id: uuid.UUID
    log_status: str


@router.get("/dashboard/metrics", response_model=DashboardMetricsResponse)
async def get_dashboard_metrics(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> DashboardMetricsResponse:
    settings = get_settings()
    stmt = select(
        func.count(PipelineRun.id),
        func.coalesce(
            func.sum(case((PipelineRun.conclusion.in_(FAILED_CONCLUSIONS), 1), else_=0)), 0
        ),
        func.coalesce(
            func.sum(case((PipelineRun.log_status.in_(("pending", "fetching")), 1), else_=0)), 0
        ),
    )
    row = (await db.execute(stmt)).one()
    return DashboardMetricsResponse(
        total_runs=int(row[0] or 0),
        failed_runs=int(row[1] or 0),
        pending_log_fetches=int(row[2] or 0),
        investigations=None,
        awaiting_review=None,
        github_app_configured=settings.github_app_configured,
        allowed_repository=settings.github_allowed_repository,
    )


@router.get("/pipelines", response_model=PipelineListResponse)
async def list_pipelines(
    db: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PipelineListResponse:
    total = int((await db.execute(select(func.count(PipelineRun.id)))).scalar_one() or 0)
    stmt = (
        select(PipelineRun)
        .order_by(PipelineRun.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    runs = (await db.execute(stmt)).scalars().all()
    return PipelineListResponse(
        items=[PipelineRunSummaryOut.model_validate(run) for run in runs],
        total=total,
    )


@router.get("/pipelines/{pipeline_id}", response_model=PipelineDetailResponse)
async def get_pipeline_detail(
    pipeline_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PipelineDetailResponse:
    stmt = (
        select(PipelineRun)
        .options(selectinload(PipelineRun.jobs))
        .where(PipelineRun.id == pipeline_id)
    )
    run = (await db.execute(stmt)).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline run not found")
    return PipelineDetailResponse.model_validate(run)


@router.post(
    "/pipelines/{pipeline_id}/sync",
    response_model=SyncTriggeredResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def sync_pipeline_logs(
    pipeline_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> SyncTriggeredResponse:
    settings = get_settings()
    if not settings.github_app_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub App credentials are not configured",
        )

    stmt = select(PipelineRun).where(PipelineRun.id == pipeline_id)
    run = (await db.execute(stmt)).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline run not found")

    run.log_status = "pending"
    run.log_error = None
    await db.commit()

    background_tasks.add_task(ingest_pipeline_run, run.id)
    return SyncTriggeredResponse(accepted=True, pipeline_id=run.id, log_status="pending")
