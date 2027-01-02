from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import ClassificationDecision, ErrorEvent, Investigation, PipelineRun
from app.services.classifier import (
    ClassificationEventInput,
    ClassificationInput,
    get_jev_classifier,
)
from app.services.router import route_classification

FAILED_RUN_CONCLUSIONS = {
    "failure",
    "timed_out",
    "cancelled",
    "startup_failure",
    "action_required",
}


async def classify_and_route_run(
    db: AsyncSession, run: PipelineRun
) -> tuple[ClassificationDecision, Investigation] | None:
    """Run JEV classification and deterministic routing for a failed PipelineRun."""
    if (run.conclusion or "").lower() not in FAILED_RUN_CONCLUSIONS:
        return None

    settings = get_settings()
    events = (
        (
            await db.execute(
                select(ErrorEvent)
                .where(ErrorEvent.pipeline_run_id == run.id)
                .order_by(ErrorEvent.created_at.asc())
            )
        )
        .scalars()
        .all()
    )

    event_inputs = [
        ClassificationEventInput(
            event_id=str(ev.id),
            category=ev.category,
            confidence=ev.confidence,
            severity=ev.severity,
            failed_step=ev.failed_step,
            title=ev.title,
            summary=ev.summary,
            metadata_tags=ev.metadata_tags,
        )
        for ev in events
    ]

    classifier = get_jev_classifier(settings)
    classification = await classifier.classify(
        ClassificationInput(
            pipeline_run_id=str(run.id),
            workflow_name=run.workflow_name,
            conclusion=run.conclusion,
            events=event_inputs,
        )
    )
    routing = route_classification(
        classification,
        events_count=len(events),
        high_threshold=settings.jev_high_confidence_threshold,
        medium_threshold=settings.jev_medium_confidence_threshold,
    )

    cls_stmt = (
        insert(ClassificationDecision)
        .values(
            id=uuid.uuid4(),
            pipeline_run_id=run.id,
            provider=classification.provider,
            category=classification.category,
            confidence=classification.confidence,
            security_finding=classification.security_finding,
            route=routing.route,
            routing_reason=routing.reason,
            rationale=classification.rationale,
            evidence_event_ids=classification.evidence_event_ids,
            policy_snapshot=routing.threshold_applied,
        )
        .on_conflict_do_update(
            index_elements=[ClassificationDecision.pipeline_run_id],
            set_={
                "provider": classification.provider,
                "category": classification.category,
                "confidence": classification.confidence,
                "security_finding": classification.security_finding,
                "route": routing.route,
                "routing_reason": routing.reason,
                "rationale": classification.rationale,
                "evidence_event_ids": classification.evidence_event_ids,
                "policy_snapshot": routing.threshold_applied,
            },
        )
        .returning(ClassificationDecision.id)
    )
    cls_id = (await db.execute(cls_stmt)).scalar_one()

    inv_state = "human_triage" if routing.requires_human_triage else "pending"
    inv_stmt = (
        insert(Investigation)
        .values(
            id=uuid.uuid4(),
            pipeline_run_id=run.id,
            classification_id=cls_id,
            state=inv_state,
            route=routing.route,
            category=classification.category,
            confidence=classification.confidence,
            max_retries=settings.investigation_max_retries,
        )
        .on_conflict_do_update(
            index_elements=[Investigation.pipeline_run_id],
            set_={
                "classification_id": cls_id,
                "state": inv_state,
                "route": routing.route,
                "category": classification.category,
                "confidence": classification.confidence,
                "max_retries": settings.investigation_max_retries,
                "error_message": None,
            },
        )
        .returning(Investigation.id)
    )
    inv_id = (await db.execute(inv_stmt)).scalar_one()

    cls_row = (
        await db.execute(select(ClassificationDecision).where(ClassificationDecision.id == cls_id))
    ).scalar_one()
    inv_row = (
        await db.execute(select(Investigation).where(Investigation.id == inv_id))
    ).scalar_one()
    return cls_row, inv_row
