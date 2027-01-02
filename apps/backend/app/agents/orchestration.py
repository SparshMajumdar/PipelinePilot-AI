from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.graph import build_investigation_graph
from app.agents.llm import LLMProvider, get_llm_provider
from app.agents.prompts import PROMPT_VERSION
from app.agents.state import (
    ACTIVE_RUNNING_STATES,
    ELIGIBLE_INVESTIGATION_ROUTES,
    INVESTIGATION_STATUS_COMPLETED,
    INVESTIGATION_STATUS_FAILED,
    INVESTIGATION_STATUS_INSUFFICIENT_EVIDENCE,
    INVESTIGATION_STATUS_RUNNING,
    INVESTIGATION_STATUS_WAITING_FOR_LLM,
    InvestigationState,
)
from app.agents.tools.github_read_tool import GitHubReadOnlyInspector
from app.agents.tools.loki_tool import fetch_bounded_failure_logs
from app.config import Settings, get_settings
from app.database.connection import SessionLocal
from app.models import Investigation, InvestigationStep, PipelineRun

logger = logging.getLogger(__name__)

_INVESTIGATION_LOCKS: dict[uuid.UUID, asyncio.Lock] = {}


class InvestigationPolicyError(RuntimeError):
    """Raised when an investigation violates Phase 4 routing or retry limits."""


def _get_lock(investigation_id: uuid.UUID) -> asyncio.Lock:
    lock = _INVESTIGATION_LOCKS.get(investigation_id)
    if lock is None:
        lock = asyncio.Lock()
        _INVESTIGATION_LOCKS[investigation_id] = lock
    return lock


async def _sync_steps(
    db: AsyncSession, investigation_id: uuid.UUID, step_records: list[dict[str, Any]]
) -> None:
    await db.execute(
        delete(InvestigationStep).where(InvestigationStep.investigation_id == investigation_id)
    )
    for rec in step_records:
        db.add(
            InvestigationStep(
                id=uuid.uuid4(),
                investigation_id=investigation_id,
                step_order=int(rec["step_order"]),
                agent_name=str(rec["agent_name"]),
                status=str(rec["status"]),
                summary=str(rec["summary"]),
                findings=dict(rec.get("findings", {})),
                evidence_refs=list(rec.get("evidence_refs", [])),
                duration_ms=rec.get("duration_ms"),
                error_message=rec.get("error_message"),
            )
        )


async def execute_investigation(
    db: AsyncSession,
    investigation_id: uuid.UUID,
    *,
    is_retry: bool = False,
    settings: Settings | None = None,
    llm_override: LLMProvider | None = None,
    github_override: GitHubReadOnlyInspector | None = None,
) -> Investigation | None:
    """Execute or resume the LangGraph root-cause investigation for an eligible Investigation."""
    cfg = settings or get_settings()
    lock = _get_lock(investigation_id)
    if lock.locked():
        logger.info("Investigation %s already executing; skipping duplicate trigger", investigation_id)
        return None

    async with lock:
        stmt = (
            select(Investigation)
            .options(
                selectinload(Investigation.pipeline_run).selectinload(PipelineRun.jobs),
                selectinload(Investigation.pipeline_run).selectinload(PipelineRun.error_events),
                selectinload(Investigation.steps),
            )
            .where(Investigation.id == investigation_id)
        )
        inv = (await db.execute(stmt)).scalar_one_or_none()
        if inv is None or inv.pipeline_run is None:
            return None

        if inv.route not in ELIGIBLE_INVESTIGATION_ROUTES:
            if is_retry:
                raise InvestigationPolicyError(
                    f"Investigation route '{inv.route}' requires human triage and cannot bypass policy."
                )
            return inv

        if inv.state in ACTIVE_RUNNING_STATES:
            logger.info("Investigation %s already in active state %s", investigation_id, inv.state)
            return inv

        if not is_retry and inv.state in {
            INVESTIGATION_STATUS_COMPLETED,
            INVESTIGATION_STATUS_INSUFFICIENT_EVIDENCE,
        }:
            return inv

        if is_retry:
            if inv.retry_count >= inv.max_retries:
                raise InvestigationPolicyError(
                    f"Investigation retry limit reached ({inv.retry_count}/{inv.max_retries})."
                )
            inv.retry_count += 1

        llm = llm_override or get_llm_provider(cfg)
        github = github_override or GitHubReadOnlyInspector(cfg)

        inv.model_provider = llm.provider_name
        inv.model_name = llm.model_name
        inv.prompt_version = PROMPT_VERSION
        inv.error_message = None

        llm_status = await llm.check_status()
        if not llm_status.reachable or not llm_status.model_available:
            inv.state = INVESTIGATION_STATUS_WAITING_FOR_LLM
            inv.error_message = llm_status.error or "Configured LLM runtime is unavailable"
            await db.commit()
            await db.refresh(inv)
            return inv

        inv.state = INVESTIGATION_STATUS_RUNNING
        inv.current_node = "initializing"
        await db.commit()

        run = inv.pipeline_run
        jobs_payload = [
            {
                "id": str(j.id),
                "github_job_id": j.github_job_id,
                "name": j.name,
                "status": j.status,
                "conclusion": j.conclusion,
                "steps_summary": j.steps_summary,
                "log_excerpt": j.log_excerpt,
                "loki_stream_label": j.loki_stream_label,
            }
            for j in run.jobs
        ]
        events_payload = [
            {
                "id": str(ev.id),
                "category": ev.category,
                "confidence": ev.confidence,
                "severity": ev.severity,
                "failed_step": ev.failed_step,
                "title": ev.title,
                "summary": ev.summary,
                "metadata_tags": ev.metadata_tags,
                "loki_reference": ev.loki_reference,
            }
            for ev in run.error_events
        ]

        log_context = await fetch_bounded_failure_logs(
            loki_url=cfg.loki_url,
            workflow_run_id=run.workflow_run_id,
            jobs=jobs_payload,
            lookback_days=cfg.log_retention_days,
        )

        repo_tree: list[str] = []
        commit_summary: dict[str, Any] = {}
        if not run.delivery_id.startswith("fixture-") and github.enabled:
            repo_tree, commit_summary = await github.load_repo_context(
                run.repository_full_name, run.head_sha
            )

        checkpoint = dict(inv.checkpoint_state or {})
        state: InvestigationState = {
            "investigation_id": str(inv.id),
            "pipeline_run_id": str(run.id),
            "repository_full_name": run.repository_full_name,
            "workflow_run_id": run.workflow_run_id,
            "workflow_name": run.workflow_name,
            "head_branch": run.head_branch,
            "head_sha": run.head_sha,
            "category": inv.category,
            "route": inv.route,
            "classification_confidence": inv.confidence,
            "error_events": events_payload,
            "jobs": jobs_payload,
            "log_context": log_context,
            "repo_tree": repo_tree,
            "commit_summary": commit_summary,
            "status": INVESTIGATION_STATUS_RUNNING,
            "current_node": "log_analysis",
            "agent_findings": dict(checkpoint.get("agent_findings", {})),
            "evidence_references": list(checkpoint.get("evidence_references", [])),
            "step_records": list(checkpoint.get("step_records", [])),
            "waiting_for_llm": False,
            "insufficient_evidence": False,
        }

        graph = build_investigation_graph(llm=llm, github=github)
        started = time.perf_counter()

        try:
            async def _stream_graph() -> None:
                async for chunk in graph.astream(state, stream_mode="updates"):
                    for node_name, update in chunk.items():
                        state.update(update)
                        inv.current_node = str(update.get("current_node", node_name))
                        if update.get("status"):
                            inv.state = str(update["status"])
                        inv.agent_findings = dict(state.get("agent_findings", {}))
                        inv.evidence_references = list(state.get("evidence_references", []))
                        inv.checkpoint_state = {
                            "agent_findings": state.get("agent_findings", {}),
                            "evidence_references": state.get("evidence_references", []),
                            "step_records": state.get("step_records", []),
                        }
                        await _sync_steps(db, inv.id, list(state.get("step_records", [])))
                        await db.commit()

            await asyncio.wait_for(_stream_graph(), timeout=cfg.investigation_timeout_seconds)
        except TimeoutError:
            inv.state = INVESTIGATION_STATUS_FAILED
            inv.error_message = (
                f"Investigation workflow timed out after {cfg.investigation_timeout_seconds}s"
            )
            inv.execution_duration_ms = max(1, int((time.perf_counter() - started) * 1000))
            await db.commit()
            await db.refresh(inv)
            return inv

        inv.execution_duration_ms = max(1, int((time.perf_counter() - started) * 1000))
        inv.error_message = state.get("error_message")

        report = state.get("root_cause_report")
        if report:
            inv.root_cause = str(report.get("root_cause", ""))
            inv.hypothesis = inv.root_cause
            inv.is_confirmed = bool(report.get("is_confirmed", False))
            inv.root_cause_confidence = float(report.get("confidence", 0.0))
            inv.affected_files = list(report.get("affected_files", []))
            inv.proposed_changes = list(report.get("proposed_changes", []))
            inv.explanation = str(report.get("explanation", ""))
            inv.validation_recommendations = list(report.get("validation_recommendations", []))
            inv.risks = list(report.get("risks", []))
            inv.state = (
                INVESTIGATION_STATUS_INSUFFICIENT_EVIDENCE
                if state.get("insufficient_evidence")
                else INVESTIGATION_STATUS_COMPLETED
            )
        elif state.get("waiting_for_llm"):
            inv.state = INVESTIGATION_STATUS_WAITING_FOR_LLM
        elif state.get("status") == INVESTIGATION_STATUS_FAILED:
            inv.state = INVESTIGATION_STATUS_FAILED

        await db.commit()
        await db.refresh(inv)
        return inv


async def run_investigation_background(
    investigation_id: uuid.UUID, *, is_retry: bool = False
) -> None:
    """Background task entry point opening its own database session."""
    async with SessionLocal() as db:
        try:
            await execute_investigation(db, investigation_id, is_retry=is_retry)
        except (InvestigationPolicyError, RuntimeError, ValueError) as exc:
            logger.warning("Background investigation %s stopped: %s", investigation_id, exc)
