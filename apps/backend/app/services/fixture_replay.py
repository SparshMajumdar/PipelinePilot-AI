from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import PipelineRun, WebhookDelivery
from app.services.classification_orchestrator import classify_and_route_run
from app.services.github_app import GitHubJobRecord
from app.services.pipeline_ingestion import persist_job_and_events

FIXTURES_DIR = Path(__file__).resolve().parents[1] / "fixtures"
_FIXTURE_NAME_RE = re.compile(r"^[a-z0-9_-]+$")


class FixtureNotFoundError(FileNotFoundError):
    """Raised when a requested replay fixture does not exist."""


@dataclass(slots=True)
class FixtureDescriptor:
    name: str
    description: str
    repository: str
    workflow_name: str
    conclusion: str


def list_fixtures() -> list[FixtureDescriptor]:
    """Return available replayable workflow failure fixtures."""
    if not FIXTURES_DIR.is_dir():
        return []
    descriptors: list[FixtureDescriptor] = []
    for path in sorted(FIXTURES_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        job = data.get("job", {})
        descriptors.append(
            FixtureDescriptor(
                name=str(data.get("name", path.stem)),
                description=str(data.get("description", "")),
                repository=str(data.get("repository", "")),
                workflow_name=str(data.get("workflow_name", "CI")),
                conclusion=str(job.get("conclusion", "failure")),
            )
        )
    return descriptors


def load_fixture(fixture_name: str) -> dict[str, Any]:
    """Load and validate a single replayable fixture JSON by slug name."""
    if not _FIXTURE_NAME_RE.match(fixture_name):
        raise FixtureNotFoundError(f"Invalid fixture name: {fixture_name!r}")
    path = FIXTURES_DIR / f"{fixture_name}.json"
    if not path.is_file():
        raise FixtureNotFoundError(f"Fixture {fixture_name!r} not found")
    return json.loads(path.read_text(encoding="utf-8"))


async def replay_fixture(db: AsyncSession, fixture_name: str) -> PipelineRun:
    """Replay a failure fixture through the full Phase 3 normalization & extraction pipeline."""
    data = load_fixture(fixture_name)
    settings = get_settings()

    repo = str(data["repository"])
    workflow_name = str(data["workflow_name"])
    head_branch = str(data["head_branch"])
    head_sha = str(data["head_sha"])
    job_data = data["job"]
    raw_log = str(data["raw_log"])

    now_ms = int(time.time() * 1000)
    delivery_id = f"fixture-{fixture_name}-{uuid.uuid4().hex[:8]}"
    workflow_run_id = now_ms
    github_job_id = now_ms + 1
    run_html_url = f"https://github.com/{repo}/actions/runs/{workflow_run_id}"

    selected_payload = {
        "action": "completed",
        "fixture": fixture_name,
        "repository": {"full_name": repo},
        "workflow_run": {
            "id": workflow_run_id,
            "name": workflow_name,
            "head_branch": head_branch,
            "head_sha": head_sha,
            "status": "completed",
            "conclusion": str(job_data.get("conclusion", "failure")),
            "html_url": run_html_url,
        },
    }

    db.add(
        WebhookDelivery(
            delivery_id=delivery_id,
            event_type="workflow_run",
            action="completed",
            repository_full_name=repo,
            workflow_run_id=workflow_run_id,
            workflow_name=workflow_name,
            head_branch=head_branch,
            head_sha=head_sha,
            status="completed",
            conclusion=str(job_data.get("conclusion", "failure")),
            html_url=run_html_url,
            event_payload=selected_payload,
        )
    )

    run = PipelineRun(
        id=uuid.uuid4(),
        delivery_id=delivery_id,
        repository_full_name=repo,
        workflow_run_id=workflow_run_id,
        workflow_name=workflow_name,
        run_number=None,
        head_branch=head_branch,
        head_sha=head_sha,
        status="completed",
        conclusion=str(job_data.get("conclusion", "failure")),
        html_url=run_html_url,
        log_status="fetching",
        jobs_count=1,
        failed_jobs_count=1,
    )
    db.add(run)
    await db.flush()

    job_record = GitHubJobRecord(
        github_job_id=github_job_id,
        name=str(job_data.get("name", "fixture-job")),
        status=str(job_data.get("status", "completed")),
        conclusion=str(job_data.get("conclusion", "failure")),
        html_url=f"{run_html_url}/job/{github_job_id}",
        started_at=None,
        completed_at=None,
        steps_summary=list(job_data.get("steps_summary", [])),
    )

    loki_pushed, _ = await persist_job_and_events(
        db,
        run=run,
        job=job_record,
        raw_log=raw_log,
        loki_url=settings.loki_url,
        extract_events=True,
    )
    run.loki_pushed = loki_pushed
    run.log_status = "fetched"
    await db.flush()
    await classify_and_route_run(db, run)
    await db.commit()
    await db.refresh(run)
    return run
