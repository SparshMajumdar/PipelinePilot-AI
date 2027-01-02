from __future__ import annotations

import json
from typing import Any

from app.agents.llm import LLMProvider
from app.agents.nodes.common import run_agent_step
from app.agents.prompts import wrap_untrusted_evidence
from app.agents.prompts.log_analysis import LOG_ANALYSIS_SYSTEM_PROMPT
from app.agents.schemas import LogAnalysisOutput
from app.agents.state import INVESTIGATION_STATUS_ANALYZING_LOGS, InvestigationState


def _decide_specialist_agents(
    category: str,
    log_output: LogAnalysisOutput,
    error_events: list[dict[str, Any]],
) -> tuple[bool, bool, bool]:
    blob = " ".join(
        [category, log_output.summary, *log_output.key_errors, *log_output.failure_patterns]
    ).lower()

    has_file_hints = bool(log_output.affected_files_hint) or any(
        "file_path" in (ev.get("metadata_tags") or {}) for ev in error_events
    )
    run_code = has_file_hints or category in {
        "lint_error",
        "type_error",
        "test_failure",
        "build_error",
        "unknown_failure",
    }
    run_dep = category in {"dependency_error", "build_error"} or any(
        kw in blob for kw in ("npm", "package", "lockfile", "module not found", "pip", "requirements")
    )
    run_infra = category in {
        "docker_error",
        "migration_error",
        "runtime_timeout",
        "permission_error",
    } or any(
        kw in blob for kw in ("docker", "compose", "postgres", "5432", "workflow", "yml", "timeout")
    )
    return run_code, run_dep, run_infra


async def log_analysis_node(
    state: InvestigationState, *, llm: LLMProvider
) -> dict[str, Any]:
    log_jobs = state.get("log_context", {}).get("jobs", [])
    events = state.get("error_events", [])

    log_blocks = []
    for job in log_jobs[:1]:
        header = (
            f"Job: {job.get('job_name')} (github_job_id={job.get('github_job_id')}, "
            f"conclusion={job.get('conclusion')}, source={job.get('source')})"
        )
        steps_txt = json.dumps(job.get("steps_summary", [])[:12])
        body = f"{header}\nSteps: {steps_txt}\nLogs:\n{job.get('log_text', '')}"
        log_blocks.append(wrap_untrusted_evidence(f"job:{job.get('job_name')}", body, max_chars=2600))

    events_block = wrap_untrusted_evidence(
        "error_events", json.dumps(events[:3], default=str), max_chars=1400
    )

    user_prompt = (
        f"Workflow: {state.get('workflow_name')} | Category: {state.get('category')} | "
        f"Repo: {state.get('repository_full_name')}\n\n"
        f"Extracted Error Events:\n{events_block}\n\n"
        f"Job Logs:\n{''.join(log_blocks) or 'No job logs available.'}"
    )

    output, update = await run_agent_step(
        state,
        llm=llm,
        agent_name="log_analysis",
        running_status=INVESTIGATION_STATUS_ANALYZING_LOGS,
        system_prompt=LOG_ANALYSIS_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema=LogAnalysisOutput,
    )
    if output is not None:
        run_code, run_dep, run_infra = _decide_specialist_agents(
            str(state.get("category", "")), output, events
        )
        update["run_code_agent"] = run_code
        update["run_dependency_agent"] = run_dep
        update["run_infra_agent"] = run_infra
    return update
