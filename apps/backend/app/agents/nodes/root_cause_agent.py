from __future__ import annotations

import json
from typing import Any

from app.agents.llm import LLMProvider
from app.agents.nodes.common import run_agent_step
from app.agents.prompts import wrap_untrusted_evidence
from app.agents.prompts.root_cause_analysis import ROOT_CAUSE_ANALYSIS_SYSTEM_PROMPT
from app.agents.schemas import RootCauseAnalysisOutput
from app.agents.state import (
    INVESTIGATION_STATUS_COMPLETED,
    INVESTIGATION_STATUS_INSUFFICIENT_EVIDENCE,
    INVESTIGATION_STATUS_SYNTHESIZING,
    InvestigationState,
)


async def root_cause_analysis_node(
    state: InvestigationState, *, llm: LLMProvider
) -> dict[str, Any]:
    findings = state.get("agent_findings", {})
    events = state.get("error_events", [])

    findings_block = wrap_untrusted_evidence(
        "specialist_findings", json.dumps(findings, default=str), max_chars=3500
    )
    events_block = wrap_untrusted_evidence(
        "error_events", json.dumps(events[:2], default=str), max_chars=1200
    )

    user_prompt = (
        f"Repository: {state.get('repository_full_name')}@{str(state.get('head_sha', ''))[:7]}\n"
        f"Workflow: {state.get('workflow_name')} | Category: {state.get('category')} | "
        f"Route: {state.get('route')}\n\n"
        f"Error Events:\n{events_block}\n\n"
        f"Specialist Agent Findings:\n{findings_block}"
    )

    output, update = await run_agent_step(
        state,
        llm=llm,
        agent_name="root_cause_analysis",
        running_status=INVESTIGATION_STATUS_SYNTHESIZING,
        system_prompt=ROOT_CAUSE_ANALYSIS_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema=RootCauseAnalysisOutput,
    )
    if output is not None:
        update["root_cause_report"] = output.model_dump(mode="json")
        if output.status == "insufficient_evidence":
            update["status"] = INVESTIGATION_STATUS_INSUFFICIENT_EVIDENCE
            update["insufficient_evidence"] = True
        else:
            update["status"] = INVESTIGATION_STATUS_COMPLETED
            update["insufficient_evidence"] = False
    return update
