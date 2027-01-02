from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.orchestration import execute_investigation
from app.agents.state import ELIGIBLE_INVESTIGATION_ROUTES
from app.config import get_settings
from app.database.connection import SessionLocal
from app.models import ErrorEvent, PipelineJob, PipelineRun
from app.services.classification_orchestrator import classify_and_route_run
from app.services.error_extractor import extract_error_events
from app.services.github_app import (
    GitHubAppClient,
    GitHubAppError,
    GitHubJobRecord,
    extract_log_excerpt,
    strip_ansi_and_timestamps,
)
from app.services.loki import push_job_logs_to_loki

logger = logging.getLogger(__name__)

FAILED_CONCLUSIONS = {"failure", "timed_out", "cancelled", "startup_failure", "action_required"}


async def persist_job_and_events(
    db: AsyncSession,
    *,
    run: PipelineRun,
    job: GitHubJobRecord,
    raw_log: str | None,
    loki_url: str,
    extract_events: bool,
) -> tuple[bool, str]:
    """Upsert a PipelineJob, push normalized logs to Loki, and persist ErrorEvents."""
    excerpt: str | None = None
    loki_label: str | None = None
    loki_pushed = False
    job_log_status = "skipped"

    if raw_log is not None:
        excerpt = extract_log_excerpt(raw_log)
        clean_lines = strip_ansi_and_timestamps(raw_log)
        pushed, loki_info = await push_job_logs_to_loki(
            loki_url,
            repository=run.repository_full_name,
            workflow=run.workflow_name,
            run_id=run.workflow_run_id,
            job_id=job.github_job_id,
            job_name=job.name,
            conclusion=job.conclusion or "unknown",
            lines=clean_lines,
        )
        if pushed:
            loki_pushed = True
            loki_label = loki_info
        job_log_status = "fetched"

    stmt = (
        insert(PipelineJob)
        .values(
            id=uuid.uuid4(),
            pipeline_run_id=run.id,
            github_job_id=job.github_job_id,
            name=job.name,
            status=job.status,
            conclusion=job.conclusion,
            html_url=job.html_url,
            started_at=job.started_at,
            completed_at=job.completed_at,
            steps_summary=job.steps_summary,
            log_status=job_log_status,
            log_excerpt=excerpt,
            loki_stream_label=loki_label,
        )
        .on_conflict_do_update(
            constraint="uq_pipeline_jobs_run_github_job",
            set_={
                "name": job.name,
                "status": job.status,
                "conclusion": job.conclusion,
                "html_url": job.html_url,
                "started_at": job.started_at,
                "completed_at": job.completed_at,
                "steps_summary": job.steps_summary,
                "log_status": job_log_status,
                "log_excerpt": excerpt,
                "loki_stream_label": loki_label,
            },
        )
        .returning(PipelineJob.id)
    )
    job_uuid = (await db.execute(stmt)).scalar_one()

    await db.execute(delete(ErrorEvent).where(ErrorEvent.pipeline_job_id == job_uuid))

    if extract_events and raw_log is not None:
        extracted = extract_error_events(
            raw_log,
            job_name=job.name,
            steps_summary=job.steps_summary,
            loki_reference=loki_label,
        )
        for ev in extracted:
            db.add(
                ErrorEvent(
                    id=uuid.uuid4(),
                    pipeline_run_id=run.id,
                    pipeline_job_id=job_uuid,
                    category=ev.category,
                    confidence=ev.confidence,
                    severity=ev.severity,
                    fingerprint=ev.fingerprint,
                    failed_step=ev.failed_step,
                    title=ev.title,
                    summary=ev.summary,
                    evidence_lines=ev.evidence_lines,
                    metadata_tags=ev.metadata_tags,
                    loki_reference=ev.loki_reference,
                )
            )

    return loki_pushed, job_log_status


async def ingest_pipeline_run(pipeline_run_id: uuid.UUID) -> None:
    """Fetch GitHub Actions jobs, failed job logs, and extract structured error events."""
    settings = get_settings()
    async with SessionLocal() as db:
        result = await db.execute(select(PipelineRun).where(PipelineRun.id == pipeline_run_id))
        run = result.scalar_one_or_none()
        if run is None:
            logger.warning("PipelineRun %s not found for ingestion", pipeline_run_id)
            return

        pem = settings.resolve_private_key_pem()
        if not settings.github_app_id or not pem:
            run.log_status = "skipped"
            run.log_error = "GitHub App ID or private key PEM is not configured"
            await db.commit()
            return

        run.log_status = "fetching"
        run.log_error = None
        await db.commit()

        client = GitHubAppClient(app_id=settings.github_app_id, private_key_pem=pem)
        try:
            token, jobs = await client.fetch_workflow_jobs(
                run.repository_full_name, run.workflow_run_id
            )
        except GitHubAppError as exc:
            logger.warning("Job metadata fetch failed for run %s: %s", run.workflow_run_id, exc)
            run.log_status = "failed"
            run.log_error = str(exc)[:1000]
            await db.commit()
            return
        except Exception as exc:  # pragma: no cover - defensive guard
            logger.exception("Unexpected error fetching jobs for run %s", run.workflow_run_id)
            run.log_status = "failed"
            run.log_error = f"Unexpected ingestion error: {type(exc).__name__}"
            await db.commit()
            return

        loki_any_pushed = False
        job_errors: list[str] = []
        failed_count = 0
        any_failed_job = any((j.conclusion or "").lower() in FAILED_CONCLUSIONS for j in jobs)
        run_failed = (run.conclusion or "").lower() in FAILED_CONCLUSIONS

        for job in jobs:
            is_failed = (job.conclusion or "").lower() in FAILED_CONCLUSIONS
            if is_failed:
                failed_count += 1

            raw_log: str | None = None
            should_fetch = is_failed or (run_failed and not any_failed_job)
            if should_fetch:
                try:
                    raw_log = await client.fetch_job_log_text(
                        run.repository_full_name, job.github_job_id, token
                    )
                except GitHubAppError as exc:
                    job_errors.append(f"{job.name}: {exc}")

            if raw_log is None and should_fetch:
                # Persist metadata with failed log_status when log download fails
                await _upsert_failed_log_job(db, run.id, job)
                continue

            pushed, _ = await persist_job_and_events(
                db,
                run=run,
                job=job,
                raw_log=raw_log,
                loki_url=settings.loki_url,
                extract_events=should_fetch,
            )
            if pushed:
                loki_any_pushed = True

        run.jobs_count = len(jobs)
        run.failed_jobs_count = failed_count
        run.loki_pushed = loki_any_pushed
        if job_errors:
            run.log_status = "partial"
            run.log_error = "; ".join(job_errors)[:1000]
        else:
            run.log_status = "fetched"
            run.log_error = None
        await db.flush()
        cls_result = await classify_and_route_run(db, run)
        await db.commit()

        if cls_result is not None and settings.investigation_auto_run:
            _, inv = cls_result
            if inv.route in ELIGIBLE_INVESTIGATION_ROUTES:
                await execute_investigation(db, inv.id, is_retry=False)


async def _upsert_failed_log_job(
    db: AsyncSession, pipeline_run_id: uuid.UUID, job: GitHubJobRecord
) -> None:
    stmt: Any = (
        insert(PipelineJob)
        .values(
            id=uuid.uuid4(),
            pipeline_run_id=pipeline_run_id,
            github_job_id=job.github_job_id,
            name=job.name,
            status=job.status,
            conclusion=job.conclusion,
            html_url=job.html_url,
            started_at=job.started_at,
            completed_at=job.completed_at,
            steps_summary=job.steps_summary,
            log_status="failed",
        )
        .on_conflict_do_update(
            constraint="uq_pipeline_jobs_run_github_job",
            set_={
                "name": job.name,
                "status": job.status,
                "conclusion": job.conclusion,
                "html_url": job.html_url,
                "started_at": job.started_at,
                "completed_at": job.completed_at,
                "steps_summary": job.steps_summary,
                "log_status": "failed",
            },
        )
    )
    await db.execute(stmt)
