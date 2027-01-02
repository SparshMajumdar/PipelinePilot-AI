from __future__ import annotations

import logging
import time
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from app.agents.llm import (
    LLMProvider,
    LLMTimeoutError,
    LLMUnavailableError,
    MalformedLLMOutputError,
)
from app.agents.state import (
    INVESTIGATION_STATUS_FAILED,
    INVESTIGATION_STATUS_WAITING_FOR_LLM,
    InvestigationState,
)

SchemaT = TypeVar("SchemaT", bound=BaseModel)


def record_step(
    state: InvestigationState,
    *,
    agent_name: str,
    status: str,
    summary: str,
    findings: dict[str, Any],
    evidence_refs: list[dict[str, Any]] | None = None,
    duration_ms: int | None = None,
    error_message: str | None = None,
) -> dict[str, Any]:
    steps = list(state.get("step_records", []))
    steps = [s for s in steps if s.get("agent_name") != agent_name]
    steps.append(
        {
            "step_order": len(steps) + 1,
            "agent_name": agent_name,
            "status": status,
            "summary": summary[:1500],
            "findings": findings,
            "evidence_refs": evidence_refs or [],
            "duration_ms": duration_ms,
            "error_message": error_message,
        }
    )

    all_findings = dict(state.get("agent_findings", {}))
    all_findings[agent_name] = findings

    all_refs = list(state.get("evidence_references", []))
    if evidence_refs:
        existing = {(r.get("source_type"), r.get("reference")) for r in all_refs}
        for ref in evidence_refs:
            key = (ref.get("source_type"), ref.get("reference"))
            if key not in existing:
                all_refs.append(ref)
                existing.add(key)

    return {
        "step_records": steps,
        "agent_findings": all_findings,
        "evidence_references": all_refs,
    }


async def run_agent_step(
    state: InvestigationState,
    *,
    llm: LLMProvider,
    agent_name: str,
    running_status: str,
    system_prompt: str,
    user_prompt: str,
    schema: type[SchemaT],
) -> tuple[SchemaT | None, dict[str, Any]]:
    """Execute one structured LLM agent step with checkpoint resume and explicit error handling."""
    existing = state.get("agent_findings", {}).get(agent_name)
    if existing and existing.get("status") in {"completed", "insufficient_evidence"}:
        try:
            cached = schema.model_validate(existing)
            return cached, {"current_node": agent_name, "status": running_status}
        except ValidationError as exc:
            logging.getLogger(__name__).debug("Invalid cached checkpoint for %s: %s", agent_name, exc)

    started = time.perf_counter()
    try:
        output = await llm.invoke_structured(system_prompt, user_prompt, schema)
        elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
        data = output.model_dump(mode="json")
        refs = data.get("evidence_refs", [])
        update = record_step(
            state,
            agent_name=agent_name,
            status=str(data.get("status", "completed")),
            summary=str(data.get("summary", "")),
            findings=data,
            evidence_refs=refs,
            duration_ms=elapsed_ms,
        )
        update["current_node"] = agent_name
        update["status"] = running_status
        return output, update
    except LLMUnavailableError as exc:
        elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
        update = record_step(
            state,
            agent_name=agent_name,
            status="failed",
            summary=f"LLM unavailable during {agent_name}.",
            findings={"status": "failed"},
            duration_ms=elapsed_ms,
            error_message=str(exc),
        )
        update.update(
            {
                "current_node": agent_name,
                "status": INVESTIGATION_STATUS_WAITING_FOR_LLM,
                "waiting_for_llm": True,
                "error_message": str(exc),
            }
        )
        return None, update
    except (LLMTimeoutError, MalformedLLMOutputError) as exc:
        elapsed_ms = max(1, int((time.perf_counter() - started) * 1000))
        update = record_step(
            state,
            agent_name=agent_name,
            status="failed",
            summary=f"{agent_name} failed: {exc}",
            findings={"status": "failed"},
            duration_ms=elapsed_ms,
            error_message=str(exc),
        )
        update.update(
            {
                "current_node": agent_name,
                "status": INVESTIGATION_STATUS_FAILED,
                "error_message": str(exc),
            }
        )
        return None, update
