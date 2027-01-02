from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.orchestration import run_investigation_background
from app.agents.state import ELIGIBLE_INVESTIGATION_ROUTES
from app.api.routes.classifications import ClassificationOut, InvestigationOut
from app.config import get_settings
from app.database.connection import get_db
from app.models import (
    ClassificationDecision,
    ErrorEvent,
    Investigation,
    PipelineJob,
    PipelineRun,
)
from app.services.fixture_replay import (
    FixtureNotFoundError,
    list_fixtures,
    replay_fixture,
)
from app.services.log_normalizer import normalize_log_lines
from app.services.loki import query_job_logs_from_loki
from app.services.pipeline_ingestion import FAILED_CONCLUSIONS, ingest_pipeline_run
from app.services.retention import purge_expired_records

router = APIRouter(tags=["pipelines"])


class ErrorEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pipeline_run_id: uuid.UUID
    pipeline_job_id: uuid.UUID
    category: str
    confidence: float
    severity: str
    fingerprint: str
    failed_step: str | None
    title: str
    summary: str
    evidence_lines: list[dict[str, Any]]
    metadata_tags: dict[str, Any]
    loki_reference: str | None
    created_at: datetime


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
    error_events_count: int = 0
    route: str | None = None
    classified_category: str | None = None
    classification_confidence: float | None = None
    created_at: datetime
    updated_at: datetime


class PipelineListResponse(BaseModel):
    items: list[PipelineRunSummaryOut]
    total: int


class PipelineDetailResponse(PipelineRunSummaryOut):
    jobs: list[PipelineJobOut]
    error_events: list[ErrorEventOut]
    classification: ClassificationOut | None = None
    investigation: InvestigationOut | None = None


class ErrorEventListResponse(BaseModel):
    items: list[ErrorEventOut]
    total: int


class JobLogStreamResponse(BaseModel):
    pipeline_id: uuid.UUID
    job_id: uuid.UUID
    source: str
    lines: list[str]
    notice: str | None = None


class FixtureInfoOut(BaseModel):
    name: str
    description: str
    repository: str
    workflow_name: str
    conclusion: str


class FixtureListResponse(BaseModel):
    items: list[FixtureInfoOut]


class RetentionPurgeResponse(BaseModel):
    dry_run: bool
    log_retention_days: int
    event_retention_days: int
    excerpts_to_redact: int
    runs_to_delete: int
    deliveries_to_delete: int


class DashboardMetricsResponse(BaseModel):
    total_runs: int
    failed_runs: int
    pending_log_fetches: int
    error_events_count: int
    investigations: int | None = None
    awaiting_review: int | None = None
    routing_breakdown: dict[str, int]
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
    events_count = int((await db.execute(select(func.count(ErrorEvent.id)))).scalar_one() or 0)
    inv_rows = (
        await db.execute(
            select(Investigation.route, func.count(Investigation.id)).group_by(Investigation.route)
        )
    ).all()
    breakdown = {
        "category_investigation": 0,
        "general_investigation": 0,
        "human_triage": 0,
    }
    total_inv = 0
    for route_name, count in inv_rows:
        cnt = int(count or 0)
        total_inv += cnt
        if route_name in breakdown:
            breakdown[route_name] = cnt

    return DashboardMetricsResponse(
        total_runs=int(row[0] or 0),
        failed_runs=int(row[1] or 0),
        pending_log_fetches=int(row[2] or 0),
        error_events_count=events_count,
        investigations=total_inv if total_inv > 0 else None,
        awaiting_review=None,
        routing_breakdown=breakdown,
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
    event_counts_subq = (
        select(
            ErrorEvent.pipeline_run_id,
            func.count(ErrorEvent.id).label("events_count"),
        )
        .group_by(ErrorEvent.pipeline_run_id)
        .subquery()
    )
    stmt = (
        select(
            PipelineRun,
            func.coalesce(event_counts_subq.c.events_count, 0),
            ClassificationDecision.route,
            ClassificationDecision.category,
            ClassificationDecision.confidence,
        )
        .outerjoin(event_counts_subq, PipelineRun.id == event_counts_subq.c.pipeline_run_id)
        .outerjoin(ClassificationDecision, PipelineRun.id == ClassificationDecision.pipeline_run_id)
        .order_by(PipelineRun.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    items: list[PipelineRunSummaryOut] = []
    for run, ev_count, cls_route, cls_cat, cls_conf in rows:
        summary = PipelineRunSummaryOut.model_validate(run)
        summary.error_events_count = int(ev_count or 0)
        summary.route = cls_route
        summary.classified_category = cls_cat
        summary.classification_confidence = cls_conf
        items.append(summary)
    return PipelineListResponse(items=items, total=total)


@router.get("/pipelines/{pipeline_id}", response_model=PipelineDetailResponse)
async def get_pipeline_detail(
    pipeline_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PipelineDetailResponse:
    stmt = (
        select(PipelineRun)
        .options(
            selectinload(PipelineRun.jobs),
            selectinload(PipelineRun.error_events),
            selectinload(PipelineRun.classification),
            selectinload(PipelineRun.investigation).selectinload(Investigation.steps),
        )
        .where(PipelineRun.id == pipeline_id)
    )
    run = (await db.execute(stmt)).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline run not found")
    detail = PipelineDetailResponse.model_validate(run)
    detail.error_events_count = len(run.error_events)
    if run.classification:
        detail.route = run.classification.route
        detail.classified_category = run.classification.category
        detail.classification_confidence = run.classification.confidence
    return detail


@router.get("/pipelines/{pipeline_id}/logs/{job_id}", response_model=JobLogStreamResponse)
async def get_job_log_stream(
    pipeline_id: uuid.UUID,
    job_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> JobLogStreamResponse:
    stmt = (
        select(PipelineJob, PipelineRun.workflow_run_id)
        .join(PipelineRun, PipelineJob.pipeline_run_id == PipelineRun.id)
        .where(PipelineJob.id == job_id, PipelineJob.pipeline_run_id == pipeline_id)
    )
    row = (await db.execute(stmt)).one_or_none()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline job not found")

    job, workflow_run_id = row
    settings = get_settings()
    ok, lines, notice = await query_job_logs_from_loki(
        settings.loki_url,
        run_id=workflow_run_id,
        job_id=job.github_job_id,
        lookback_days=settings.log_retention_days,
    )
    if ok and lines:
        return JobLogStreamResponse(
            pipeline_id=pipeline_id,
            job_id=job_id,
            source="loki",
            lines=lines,
        )

    fallback_lines = normalize_log_lines(job.log_excerpt) if job.log_excerpt else []
    return JobLogStreamResponse(
        pipeline_id=pipeline_id,
        job_id=job_id,
        source="postgres_excerpt" if fallback_lines else "empty",
        lines=fallback_lines,
        notice=notice or "Loki stream empty; showing bounded PostgreSQL excerpt",
    )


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


@router.get("/error-events", response_model=ErrorEventListResponse)
async def list_error_events(
    db: Annotated[AsyncSession, Depends(get_db)],
    category: Annotated[str | None, Query(max_length=64)] = None,
    fingerprint: Annotated[str | None, Query(max_length=64)] = None,
    pipeline_run_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> ErrorEventListResponse:
    filters: list[Any] = []
    if category:
        filters.append(ErrorEvent.category == category)
    if fingerprint:
        filters.append(ErrorEvent.fingerprint == fingerprint)
    if pipeline_run_id:
        filters.append(ErrorEvent.pipeline_run_id == pipeline_run_id)

    total = int(
        (await db.execute(select(func.count(ErrorEvent.id)).where(*filters))).scalar_one() or 0
    )
    stmt = (
        select(ErrorEvent)
        .where(*filters)
        .order_by(ErrorEvent.created_at.desc())
        .limit(limit)
    )
    events = (await db.execute(stmt)).scalars().all()
    return ErrorEventListResponse(
        items=[ErrorEventOut.model_validate(ev) for ev in events],
        total=total,
    )


@router.get("/fixtures", response_model=FixtureListResponse)
async def get_available_fixtures() -> FixtureListResponse:
    items = [
        FixtureInfoOut(
            name=f.name,
            description=f.description,
            repository=f.repository,
            workflow_name=f.workflow_name,
            conclusion=f.conclusion,
        )
        for f in list_fixtures()
    ]
    return FixtureListResponse(items=items)


@router.post(
    "/fixtures/{fixture_name}/replay",
    response_model=PipelineRunSummaryOut,
    status_code=status.HTTP_201_CREATED,
)
async def replay_failure_fixture(
    fixture_name: str,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> PipelineRunSummaryOut:
    settings = get_settings()
    try:
        run = await replay_fixture(db, fixture_name)
    except FixtureNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    events_count = int(
        (
            await db.execute(
                select(func.count(ErrorEvent.id)).where(ErrorEvent.pipeline_run_id == run.id)
            )
        ).scalar_one()
        or 0
    )
    inv_row = (
        await db.execute(select(Investigation).where(Investigation.pipeline_run_id == run.id))
    ).scalar_one_or_none()
    if (
        inv_row is not None
        and settings.investigation_auto_run
        and inv_row.route in ELIGIBLE_INVESTIGATION_ROUTES
    ):
        background_tasks.add_task(run_investigation_background, inv_row.id)

    summary = PipelineRunSummaryOut.model_validate(run)
    summary.error_events_count = events_count
    return summary


@router.post("/retention/purge", response_model=RetentionPurgeResponse)
async def run_retention_purge(
    db: Annotated[AsyncSession, Depends(get_db)],
    dry_run: bool = True,
) -> RetentionPurgeResponse:
    settings = get_settings()
    res = await purge_expired_records(
        db,
        log_retention_days=settings.log_retention_days,
        event_retention_days=settings.event_retention_days,
        dry_run=dry_run,
    )
    return RetentionPurgeResponse(
        dry_run=res.dry_run,
        log_retention_days=res.log_retention_days,
        event_retention_days=res.event_retention_days,
        excerpts_to_redact=res.excerpts_to_redact,
        runs_to_delete=res.runs_to_delete,
        deliveries_to_delete=res.deliveries_to_delete,
    )
