from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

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
    created_at: datetime
    updated_at: datetime


class InvestigationDetailOut(InvestigationOut):
    classification: ClassificationOut


class InvestigationListResponse(BaseModel):
    items: list[InvestigationOut]
    total: int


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
        .options(selectinload(Investigation.classification))
        .where(Investigation.id == investigation_id)
    )
    inv = (await db.execute(stmt)).scalar_one_or_none()
    if inv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation not found")
    return InvestigationDetailOut.model_validate(inv)


@router.post("/pipelines/{pipeline_id}/classify", response_model=ClassificationOut)
async def classify_pipeline_run(
    pipeline_id: uuid.UUID,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ClassificationOut:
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
    cls_row, _ = result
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
