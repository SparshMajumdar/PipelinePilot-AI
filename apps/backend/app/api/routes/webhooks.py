import hashlib
import hmac
import json
import logging
import uuid
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.database.connection import get_db
from app.models import PipelineRun, WebhookDelivery
from app.services.pipeline_ingestion import ingest_pipeline_run

logger = logging.getLogger(__name__)
router = APIRouter(tags=["webhooks"])
MAX_WEBHOOK_BYTES = 1_048_576


class WorkflowRun(BaseModel):
    id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=255)
    run_number: int | None = Field(default=None, gt=0)
    head_branch: str = Field(min_length=1, max_length=255)
    head_sha: str = Field(min_length=1, max_length=64)
    status: str = Field(min_length=1, max_length=40)
    conclusion: str | None = Field(default=None, max_length=40)
    html_url: str = Field(min_length=1, max_length=2048)


class Repository(BaseModel):
    full_name: str = Field(min_length=3, max_length=255)


class WorkflowRunEvent(BaseModel):
    action: str = Field(min_length=1, max_length=80)
    repository: Repository
    workflow_run: WorkflowRun


async def _read_bounded_body(request: Request) -> bytes:
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_WEBHOOK_BYTES:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail="Webhook payload is too large",
                )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid Content-Length"
            ) from exc

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_WEBHOOK_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Webhook payload is too large",
            )
        chunks.append(chunk)
    return b"".join(chunks)


def _verify_signature(raw_body: bytes, signature: str | None, secret: str) -> bool:
    if not signature or not signature.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected)


@router.post("/webhooks/github", status_code=status.HTTP_202_ACCEPTED)
async def receive_github_webhook(
    request: Request,
    response: Response,
    background_tasks: BackgroundTasks,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> dict[str, bool | str]:
    settings = get_settings()
    secret = settings.github_webhook_secret
    if secret is None or not secret.get_secret_value():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GitHub webhook is not configured",
        )

    raw_body = await _read_bounded_body(request)
    if not _verify_signature(
        raw_body,
        request.headers.get("x-hub-signature-256"),
        secret.get_secret_value(),
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook signature"
        )

    event_type = request.headers.get("x-github-event", "")
    if event_type != "workflow_run":
        return {"accepted": False, "ignored": True, "reason": "unsupported event type"}

    delivery_id = request.headers.get("x-github-delivery", "")
    if not delivery_id or len(delivery_id) > 100:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Missing or invalid delivery ID"
        )

    try:
        body = json.loads(raw_body)
        event = WorkflowRunEvent.model_validate(body)
        repository_name = event.repository.full_name
    except (json.JSONDecodeError, UnicodeDecodeError, ValidationError, KeyError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid workflow_run payload"
        ) from exc

    allowed_repository = settings.github_allowed_repository
    if allowed_repository and repository_name.casefold() != allowed_repository.casefold():
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Repository is not configured for this webhook",
        )

    if event.action != "completed":
        return {"accepted": False, "ignored": True, "reason": "workflow run is not complete"}

    run = event.workflow_run
    selected_payload = {
        "action": event.action,
        "repository": {"full_name": repository_name},
        "workflow_run": run.model_dump(mode="json"),
    }
    statement = (
        insert(WebhookDelivery)
        .values(
            delivery_id=delivery_id,
            event_type=event_type,
            action=event.action,
            repository_full_name=repository_name,
            workflow_run_id=run.id,
            workflow_name=run.name,
            head_branch=run.head_branch,
            head_sha=run.head_sha,
            status=run.status,
            conclusion=run.conclusion,
            html_url=run.html_url,
            event_payload=selected_payload,
        )
        .on_conflict_do_nothing(index_elements=[WebhookDelivery.delivery_id])
        .returning(WebhookDelivery.delivery_id)
    )

    pipeline_run_id = uuid.uuid4()
    try:
        result = await db.execute(statement)
        inserted_id = result.scalar_one_or_none()
        if inserted_id is not None:
            initial_log_status = "pending" if settings.github_app_configured else "skipped"
            initial_log_error = (
                None if settings.github_app_configured else "GitHub App credentials not configured"
            )
            db.add(
                PipelineRun(
                    id=pipeline_run_id,
                    delivery_id=delivery_id,
                    repository_full_name=repository_name,
                    workflow_run_id=run.id,
                    workflow_name=run.name,
                    run_number=run.run_number,
                    head_branch=run.head_branch,
                    head_sha=run.head_sha,
                    status=run.status,
                    conclusion=run.conclusion,
                    html_url=run.html_url,
                    log_status=initial_log_status,
                    log_error=initial_log_error,
                )
            )
        await db.commit()
    except Exception as exc:
        await db.rollback()
        logger.exception("Failed to persist GitHub webhook delivery")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Webhook event could not be stored",
        ) from exc

    duplicate = inserted_id is None
    if not duplicate and settings.github_app_configured:
        background_tasks.add_task(ingest_pipeline_run, pipeline_run_id)

    response.headers["X-PipelinePilot-Duplicate"] = str(duplicate).lower()
    return {"accepted": True, "duplicate": duplicate, "delivery_id": delivery_id}
