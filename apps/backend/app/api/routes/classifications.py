from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.llm import get_llm_provider
from app.agents.orchestration import run_investigation_background
from app.agents.prompts import PROMPT_VERSION
from app.agents.state import ACTIVE_RUNNING_STATES, ELIGIBLE_INVESTIGATION_ROUTES
from app.config import get_settings
from app.database.connection import get_db
from app.models import Investigation, PipelineRun
from app.services.benchmark import run_jev_benchmark
from app.services.classification_orchestrator import classify_and_route_run

router = APIRouter(tags=["classification"])


class ClassificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pipeline_run_id: uuid.UUID
    provider: str
    category: str
    confidence: float
    security_finding: bool
    route: str
    routing_reason: str
    rationale: str
    evidence_event_ids: list[str]
    policy_snapshot: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class InvestigationStepOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    step_order: int
    agent_name: str
    status: str
    summary: str
    findings: dict[str, Any]
    evidence_refs: list[dict[str, Any]]
    duration_ms: int | None
    error_message: str | None
    created_at: datetime


class InvestigationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    pipeline_run_id: uuid.UUID
    classification_id: uuid.UUID
    state: str
    route: str
    category: str
    confidence: float
    hypothesis: str | None
    retry_count: int = 0
    max_retries: int = 2
    current_node: str | None = None
    agent_findings: dict[str, Any] = {}
    evidence_references: list[dict[str, Any]] = []
    root_cause: str | None = None
    root_cause_confidence: float | None = None
    is_confirmed: bool = False
    affected_files: list[str] = []
    proposed_changes: list[dict[str, Any]] = []
    explanation: str | None = None
    validation_recommendations: list[str] = []
    risks: list[str] = []
    model_provider: str | None = None
    model_name: str | None = None
    prompt_version: str | None = None
    execution_duration_ms: int | None = None
    error_message: str | None = None
    steps: list[InvestigationStepOut] = []
    created_at: datetime
    updated_at: datetime


class InvestigationDetailOut(InvestigationOut):
    classification: ClassificationOut


class InvestigationListResponse(BaseModel):
    items: list[InvestigationOut]
    total: int


class InvestigationReportResponse(BaseModel):
    investigation_id: uuid.UUID
    pipeline_run_id: uuid.UUID
    classification_id: uuid.UUID
    state: str
    route: str
    category: str
    classification_confidence: float
    root_cause: str | None
    root_cause_confidence: float | None
    is_confirmed: bool
    affected_files: list[str]
    proposed_changes: list[dict[str, Any]]
    explanation: str | None
    validation_recommendations: list[str]
    risks: list[str]
    evidence_references: list[dict[str, Any]]
    model_provider: str | None
    model_name: str | None
    prompt_version: str | None
    execution_duration_ms: int | None
    retry_count: int
    max_retries: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class InvestigationAgentsResponse(BaseModel):
    investigation_id: uuid.UUID
    state: str
    current_node: str | None
    agent_findings: dict[str, Any]
    steps: list[InvestigationStepOut]


class InvestigationEvidenceResponse(BaseModel):
    investigation_id: uuid.UUID
    pipeline_run_id: uuid.UUID
    evidence_references: list[dict[str, Any]]
    error_events: list[dict[str, Any]]
    jobs: list[dict[str, Any]]


class InvestigationRetryResponse(BaseModel):
    accepted: bool
    investigation_id: uuid.UUID
    state: str
    retry_count: int
    max_retries: int


class LLMStatusResponse(BaseModel):
    provider: str
    model: str
    base_url: str
    reachable: bool
    model_available: bool
    error: str | None
    temperature: float
    connect_timeout_seconds: float
    request_timeout_seconds: float
    max_tokens: int
    num_ctx: int


class AgentsStatusResponse(BaseModel):
    prompt_version: str
    registered_agents: list[str]
    read_only_tools: list[str]
    auto_run_enabled: bool
    state_counts: dict[str, int]


class BenchmarkCaseOut(BaseModel):
    case_id: str
    expected_category: str
    actual_category: str
    expected_route: str
    actual_route: str
    expected_security_finding: bool
    actual_security_finding: bool
    confidence: float
    passed: bool


class BenchmarkReportOut(BaseModel):
    provider: str
    total_cases: int
    passed_cases: int
    category_accuracy: float
    route_accuracy: float
    mean_confidence: float
    high_threshold: float
    medium_threshold: float
    results: list[BenchmarkCaseOut]


@router.get("/investigations", response_model=InvestigationListResponse)
async def list_investigations(
    db: Annotated[AsyncSession, Depends(get_db)],
    route: Annotated[str | None, Query(max_length=48)] = None,
    state: Annotated[str | None, Query(max_length=48)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> InvestigationListResponse:
    filters: list[Any] = []
    if route:
        filters.append(Investigation.route == route)
    if state:
        filters.append(Investigation.state == state)

    total = int(
        (await db.execute(select(func.count(Investigation.id)).where(*filters))).scalar_one() or 0
    )
    rows = (
        (
            await db.execute(
                select(Investigation)
                .options(selectinload(Investigation.steps))
                .where(*filters)
                .order_by(Investigation.created_at.desc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return InvestigationListResponse(
        items=[InvestigationOut.model_validate(row) for row in rows],
        total=total,
    )


@router.get("/investigations/{investigation_id}", response_model=InvestigationDetailOut)
async def get_investigation_detail(
    investigation_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvestigationDetailOut:
    stmt = (
        select(Investigation)
        .options(selectinload(Investigation.classification), selectinload(Investigation.steps))
        .where(Investigation.id == investigation_id)
    )
    inv = (await db.execute(stmt)).scalar_one_or_none()
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found")
    return InvestigationDetailOut.model_validate(inv)


@router.get("/investigations/{investigation_id}/report", response_model=InvestigationReportResponse)
async def get_investigation_report(
    investigation_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvestigationReportResponse:
    inv = (
        await db.execute(select(Investigation).where(Investigation.id == investigation_id))
    ).scalar_one_or_none()
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found")

    return InvestigationReportResponse(
        investigation_id=inv.id,
        pipeline_run_id=inv.pipeline_run_id,
        classification_id=inv.classification_id,
        state=inv.state,
        route=inv.route,
        category=inv.category,
        classification_confidence=inv.confidence,
        root_cause=inv.root_cause,
        root_cause_confidence=inv.root_cause_confidence,
        is_confirmed=inv.is_confirmed,
        affected_files=inv.affected_files,
        proposed_changes=inv.proposed_changes,
        explanation=inv.explanation,
        validation_recommendations=inv.validation_recommendations,
        risks=inv.risks,
        evidence_references=inv.evidence_references,
        model_provider=inv.model_provider,
        model_name=inv.model_name,
        prompt_version=inv.prompt_version,
        execution_duration_ms=inv.execution_duration_ms,
        retry_count=inv.retry_count,
        max_retries=inv.max_retries,
        error_message=inv.error_message,
        created_at=inv.created_at,
        updated_at=inv.updated_at,
    )


@router.get("/investigations/{investigation_id}/agents", response_model=InvestigationAgentsResponse)
async def get_investigation_agents(
    investigation_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvestigationAgentsResponse:
    stmt = (
        select(Investigation)
        .options(selectinload(Investigation.steps))
        .where(Investigation.id == investigation_id)
    )
    inv = (await db.execute(stmt)).scalar_one_or_none()
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found")

    return InvestigationAgentsResponse(
        investigation_id=inv.id,
        state=inv.state,
        current_node=inv.current_node,
        agent_findings=inv.agent_findings,
        steps=[InvestigationStepOut.model_validate(step) for step in inv.steps],
    )


@router.get(
    "/investigations/{investigation_id}/evidence", response_model=InvestigationEvidenceResponse
)
async def get_investigation_evidence(
    investigation_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvestigationEvidenceResponse:
    stmt = (
        select(Investigation)
        .options(
            selectinload(Investigation.pipeline_run).selectinload(PipelineRun.error_events),
            selectinload(Investigation.pipeline_run).selectinload(PipelineRun.jobs),
        )
        .where(Investigation.id == investigation_id)
    )
    inv = (await db.execute(stmt)).scalar_one_or_none()
    if inv is None or inv.pipeline_run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found")

    run = inv.pipeline_run
    return InvestigationEvidenceResponse(
        investigation_id=inv.id,
        pipeline_run_id=run.id,
        evidence_references=inv.evidence_references,
        error_events=[
            {
                "id": str(ev.id),
                "category": ev.category,
                "confidence": ev.confidence,
                "failed_step": ev.failed_step,
                "title": ev.title,
                "loki_reference": ev.loki_reference,
                "metadata_tags": ev.metadata_tags,
            }
            for ev in run.error_events
        ],
        jobs=[
            {
                "id": str(j.id),
                "github_job_id": j.github_job_id,
                "name": j.name,
                "conclusion": j.conclusion,
                "log_status": j.log_status,
                "loki_stream_label": j.loki_stream_label,
            }
            for j in run.jobs
        ],
    )


@router.post(
    "/investigations/{investigation_id}/retry",
    response_model=InvestigationRetryResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_investigation(
    investigation_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> InvestigationRetryResponse:
    inv = (
        await db.execute(select(Investigation).where(Investigation.id == investigation_id))
    ).scalar_one_or_none()
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found")

    if inv.route not in ELIGIBLE_INVESTIGATION_ROUTES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Investigation route '{inv.route}' requires human triage and cannot run AI agents.",
        )

    if inv.state in ACTIVE_RUNNING_STATES:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Investigation is already running.",
        )

    if inv.retry_count >= inv.max_retries:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Retry limit reached ({inv.retry_count}/{inv.max_retries}).",
        )

    background_tasks.add_task(run_investigation_background, inv.id, is_retry=True)
    return InvestigationRetryResponse(
        accepted=True,
        investigation_id=inv.id,
        state="pending",
        retry_count=inv.retry_count,
        max_retries=inv.max_retries,
    )


@router.get("/llm/status", response_model=LLMStatusResponse)
async def get_llm_status() -> LLMStatusResponse:
    settings = get_settings()
    provider = get_llm_provider(settings)
    info = await provider.check_status()
    return LLMStatusResponse(
        provider=info.provider,
        model=info.model,
        base_url=info.base_url,
        reachable=info.reachable,
        model_available=info.model_available,
        error=info.error,
        temperature=info.temperature,
        connect_timeout_seconds=info.connect_timeout_seconds,
        request_timeout_seconds=info.request_timeout_seconds,
        max_tokens=info.max_tokens,
        num_ctx=info.num_ctx,
    )


@router.get("/agents/status", response_model=AgentsStatusResponse)
async def get_agents_status(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AgentsStatusResponse:
    settings = get_settings()
    rows = (
        await db.execute(select(Investigation.state, func.count(Investigation.id)).group_by(Investigation.state))
    ).all()
    counts = {str(state_name): int(count or 0) for state_name, count in rows}
    return AgentsStatusResponse(
        prompt_version=PROMPT_VERSION,
        registered_agents=[
            "log_analysis",
            "code_analysis",
            "dependency_analysis",
            "infrastructure_analysis",
            "root_cause_analysis",
        ],
        read_only_tools=[
            "loki_bounded_log_reader",
            "github_app_read_only_tree",
            "github_app_read_only_file",
            "github_app_read_only_commit",
        ],
        auto_run_enabled=settings.investigation_auto_run,
        state_counts=counts,
    )


@router.post("/pipelines/{pipeline_id}/classify", response_model=ClassificationOut)
async def classify_pipeline_run(
    pipeline_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClassificationOut:
    settings = get_settings()
    run = (
        await db.execute(select(PipelineRun).where(PipelineRun.id == pipeline_id))
    ).scalar_one_or_none()
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pipeline run not found")

    result = await classify_and_route_run(db, run)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only failed workflow runs can be classified for investigation",
        )
    await db.commit()
    cls_row, inv_row = result
    if settings.investigation_auto_run and inv_row.route in ELIGIBLE_INVESTIGATION_ROUTES:
        background_tasks.add_task(run_investigation_background, inv_row.id)
    return ClassificationOut.model_validate(cls_row)


@router.get("/classification/benchmark", response_model=BenchmarkReportOut)
async def get_classification_benchmark() -> BenchmarkReportOut:
    report = await run_jev_benchmark()
    return BenchmarkReportOut(
        provider=report.provider,
        total_cases=report.total_cases,
        passed_cases=report.passed_cases,
        category_accuracy=report.category_accuracy,
        route_accuracy=report.route_accuracy,
        mean_confidence=report.mean_confidence,
        high_threshold=report.high_threshold,
        medium_threshold=report.medium_threshold,
        results=[
            BenchmarkCaseOut(
                case_id=r.case_id,
                expected_category=r.expected_category,
                actual_category=r.actual_category,
                expected_route=r.expected_route,
                actual_route=r.actual_route,
                expected_security_finding=r.expected_security_finding,
                actual_security_finding=r.actual_security_finding,
                confidence=r.confidence,
                passed=r.passed,
            )
            for r in report.results
        ],
    )
