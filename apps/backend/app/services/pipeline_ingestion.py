from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.config import get_settings
from app.database.connection import SessionLocal
from app.models import PipelineJob, PipelineRun
from app.services.github_app import (
    GitHubAppClient,
    GitHubAppError,
    extract_log_excerpt,
    strip_ansi_and_timestamps,
)
from app.services.loki import push_job_logs_to_loki

logger = logging.getLogger(__name__)

FAILED_CONCLUSIONS = {"failure", "timed_out", "cancelled", "startup_failure", "action_required"}


async def ingest_pipeline_run(pipeline_run_id: uuid.UUID) -> None:
    """Fetch GitHub Actions jobs and failed job logs for a persisted PipelineRun."""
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

            job_log_status = "skipped"
            excerpt: str | None = None
            loki_label: str | None = None

            if is_failed or (run_failed and not any_failed_job):
                try:
                    raw_log = await client.fetch_job_log_text(
                        run.repository_full_name, job.github_job_id, token
                    )
                    excerpt = extract_log_excerpt(raw_log)
                    clean_lines = strip_ansi_and_timestamps(raw_log)
                    pushed, loki_info = await push_job_logs_to_loki(
                        settings.loki_url,
                        repository=run.repository_full_name,
                        workflow=run.workflow_name,
                        run_id=run.workflow_run_id,
                        job_id=job.github_job_id,
                        job_name=job.name,
                        conclusion=job.conclusion or "unknown",
                        lines=clean_lines,
                    )
                    if pushed:
                        loki_any_pushed = True
                        loki_label = loki_info
                    job_log_status = "fetched"
                except GitHubAppError as exc:
                    job_log_status = "failed"
                    job_errors.append(f"{job.name}: {exc}")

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
            )
            await db.execute(stmt)

        run.jobs_count = len(jobs)
        run.failed_jobs_count = failed_count
        run.loki_pushed = loki_any_pushed
        if job_errors:
            run.log_status = "partial"
            run.log_error = "; ".join(job_errors)[:1000]
        else:
            run.log_status = "fetched"
            run.log_error = None
        await db.commit()
