from __future__ import annotations

import json
from typing import Any

from app.agents.llm import LLMProvider
from app.agents.nodes.common import record_step, run_agent_step
from app.agents.prompts import wrap_untrusted_evidence
from app.agents.prompts.infrastructure_analysis import (
    INFRASTRUCTURE_ANALYSIS_SYSTEM_PROMPT,
)
from app.agents.schemas import InfrastructureAnalysisOutput
from app.agents.state import INVESTIGATION_STATUS_ANALYZING_INFRA, InvestigationState
from app.agents.tools.github_read_tool import (
    GitHubReadOnlyInspector,
    select_infra_files,
)


async def infrastructure_analysis_node(
    state: InvestigationState,
    *,
    llm: LLMProvider,
    github: GitHubReadOnlyInspector,
) -> dict[str, Any]:
    repo = str(state.get("repository_full_name", ""))
    ref_sha = str(state.get("head_sha", ""))
    repo_tree = state.get("repo_tree", [])
    infra_paths = select_infra_files(repo_tree)
    loaded_files = await github.read_files(repo, ref_sha, infra_paths, max_files=2)

    if not loaded_files:
        reason = (
            "No Dockerfile, docker-compose, or workflow YAML files could be retrieved for inspection."
        )
        findings = InfrastructureAnalysisOutput(
            status="insufficient_evidence",
            summary=reason,
            infra_files_checked=[],
            infra_issues=[],
            evidence_refs=[],
            insufficient_evidence_reason=reason,
        ).model_dump(mode="json")
        update = record_step(
            state,
            agent_name="infrastructure_analysis",
            status="insufficient_evidence",
            summary=reason,
            findings=findings,
            duration_ms=1,
        )
        update.update(
            {
                "current_node": "infrastructure_analysis",
                "status": INVESTIGATION_STATUS_ANALYZING_INFRA,
            }
        )
        return update

    log_findings = state.get("agent_findings", {}).get("log_analysis", {})
    file_blocks = [
        wrap_untrusted_evidence(f"infra:{path}", content, max_chars=2000)
        for path, content in loaded_files.items()
    ]
    log_block = wrap_untrusted_evidence(
        "log_analysis_summary", json.dumps(log_findings, default=str), max_chars=1000
    )

    user_prompt = (
        f"Repository: {repo}@{ref_sha[:7]}\n"
        f"Log Analysis:\n{log_block}\n\n"
        f"Infrastructure Files:\n{''.join(file_blocks)}"
    )

    _, update = await run_agent_step(
        state,
        llm=llm,
        agent_name="infrastructure_analysis",
        running_status=INVESTIGATION_STATUS_ANALYZING_INFRA,
        system_prompt=INFRASTRUCTURE_ANALYSIS_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema=InfrastructureAnalysisOutput,
    )
    return update
