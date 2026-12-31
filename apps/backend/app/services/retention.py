from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PipelineJob, PipelineRun, WebhookDelivery


@dataclass(slots=True)
class RetentionResult:
    dry_run: bool
    log_retention_days: int
    event_retention_days: int
    excerpts_to_redact: int
    runs_to_delete: int
    deliveries_to_delete: int


async def purge_expired_records(
    db: AsyncSession,
    *,
    log_retention_days: int,
    event_retention_days: int,
    dry_run: bool = True,
) -> RetentionResult:
    """Enforce bounded retention on PostgreSQL job excerpts, runs, and webhook deliveries."""
    now = datetime.now(UTC)
    log_cutoff = now - timedelta(days=max(1, log_retention_days))
    event_cutoff = now - timedelta(days=max(1, event_retention_days))

    excerpts_count = int(
        (
            await db.execute(
                select(func.count(PipelineJob.id)).where(
                    PipelineJob.created_at < log_cutoff,
                    PipelineJob.log_excerpt.is_not(None),
                )
            )
        ).scalar_one()
        or 0
    )
    runs_count = int(
        (
            await db.execute(
                select(func.count(PipelineRun.id)).where(PipelineRun.created_at < event_cutoff)
            )
        ).scalar_one()
        or 0
    )
    deliveries_count = int(
        (
            await db.execute(
                select(func.count(WebhookDelivery.delivery_id)).where(
                    WebhookDelivery.received_at < event_cutoff
                )
            )
        ).scalar_one()
        or 0
    )

    if not dry_run:
        await db.execute(
            update(PipelineJob)
            .where(PipelineJob.created_at < log_cutoff, PipelineJob.log_excerpt.is_not(None))
            .values(log_excerpt=None)
        )
        await db.execute(delete(PipelineRun).where(PipelineRun.created_at < event_cutoff))
        await db.execute(
            delete(WebhookDelivery).where(WebhookDelivery.received_at < event_cutoff)
        )
        await db.commit()

    return RetentionResult(
        dry_run=dry_run,
        log_retention_days=log_retention_days,
        event_retention_days=event_retention_days,
        excerpts_to_redact=excerpts_count,
        runs_to_delete=runs_count,
        deliveries_to_delete=deliveries_count,
    )
