from __future__ import annotations

import logging
import time

import httpx

logger = logging.getLogger(__name__)

MAX_LOKI_LINES = 1000


async def push_job_logs_to_loki(
    loki_url: str,
    *,
    repository: str,
    workflow: str,
    run_id: int,
    job_id: int,
    job_name: str,
    conclusion: str,
    lines: list[str],
) -> tuple[bool, str]:
    """Push bounded job log lines to Loki without failing the caller if Loki is down."""
    if not loki_url or not lines:
        return False, "No Loki URL or empty log lines"

    base_ts_ns = time.time_ns()
    bounded_lines = lines[-MAX_LOKI_LINES:]
    values = [[str(base_ts_ns + idx), line[:4096]] for idx, line in enumerate(bounded_lines)]

    stream_labels = {
        "service": "pipelinepilot-github",
        "repository": repository,
        "workflow": workflow,
        "run_id": str(run_id),
        "job_id": str(job_id),
        "job_name": job_name,
        "conclusion": conclusion or "unknown",
    }
    payload = {"streams": [{"stream": stream_labels, "values": values}]}
    endpoint = f"{loki_url.rstrip('/')}/loki/api/v1/push"

    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(endpoint, json=payload)
            if resp.status_code in (200, 204):
                label_str = f'service="pipelinepilot-github",run_id="{run_id}",job_id="{job_id}"'
                return True, label_str
            return False, f"Loki returned HTTP {resp.status_code}"
    except httpx.HTTPError as exc:
        logger.warning("Loki push skipped for run_id=%s job_id=%s: %s", run_id, job_id, exc)
        return False, f"Loki unreachable: {type(exc).__name__}"
