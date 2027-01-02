from __future__ import annotations

from typing import Any

from app.services.log_normalizer import normalize_log_lines, redact_secrets
from app.services.loki import query_job_logs_from_loki

MAX_LINES_PER_JOB = 120
MAX_CHARS_PER_JOB = 5500


async def fetch_bounded_failure_logs(
    *,
    loki_url: str,
    workflow_run_id: int,
    jobs: list[dict[str, Any]],
    lookback_days: int = 14,
) -> dict[str, Any]:
    """Retrieve bounded, redacted failure logs from Loki with PostgreSQL excerpt fallback."""
    failed_jobs = [
        job
        for job in jobs
        if str(job.get("conclusion") or "").lower()
        in {"failure", "timed_out", "cancelled", "startup_failure", "action_required"}
    ]
    target_jobs = failed_jobs or jobs[:2]

    collected: list[dict[str, Any]] = []
    for job in target_jobs[:3]:
        github_job_id = int(job["github_job_id"])
        job_name = str(job.get("name", "unknown"))
        loki_ok, loki_lines, _ = await query_job_logs_from_loki(
            loki_url,
            run_id=workflow_run_id,
            job_id=github_job_id,
            limit=MAX_LINES_PER_JOB,
            lookback_days=lookback_days,
        )

        if loki_ok and loki_lines:
            source = "loki"
            lines = [redact_secrets(line) for line in loki_lines[-MAX_LINES_PER_JOB:]]
        else:
            source = "postgres_excerpt"
            raw_excerpt = str(job.get("log_excerpt") or "")
            lines = normalize_log_lines(raw_excerpt)[-MAX_LINES_PER_JOB:] if raw_excerpt else []

        joined = "\n".join(lines)
        if len(joined) > MAX_CHARS_PER_JOB:
            joined = joined[-MAX_CHARS_PER_JOB:]

        collected.append(
            {
                "job_id": str(job.get("id", "")),
                "github_job_id": github_job_id,
                "job_name": job_name,
                "conclusion": job.get("conclusion"),
                "source": source,
                "loki_stream_label": job.get("loki_stream_label"),
                "steps_summary": job.get("steps_summary", []),
                "log_text": joined,
                "line_count": len(lines),
            }
        )

    return {"jobs": collected}
