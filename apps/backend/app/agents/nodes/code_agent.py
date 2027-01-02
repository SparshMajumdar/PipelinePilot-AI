from __future__ import annotations

import json
from typing import Any

from app.agents.llm import LLMProvider
from app.agents.nodes.common import record_step, run_agent_step
from app.agents.prompts import wrap_untrusted_evidence
from app.agents.prompts.code_analysis import CODE_ANALYSIS_SYSTEM_PROMPT
from app.agents.schemas import CodeAnalysisOutput
from app.agents.state import INVESTIGATION_STATUS_ANALYZING_CODE, InvestigationState
from app.agents.tools.github_read_tool import (
    GitHubReadOnlyInspector,
    resolve_candidate_paths,
)


async def code_analysis_node(
    state: InvestigationState,
    *,
    llm: LLMProvider,
    github: GitHubReadOnlyInspector,
) -> dict[str, Any]:
    log_findings = state.get("agent_findings", {}).get("log_analysis", {})
    hints: list[str] = list(log_findings.get("affected_files_hint", []))
    for ev in state.get("error_events", []):
        fp = (ev.get("metadata_tags") or {}).get("file_path")
        if isinstance(fp, str) and fp not in hints:
            hints.append(fp)

    repo = str(state.get("repository_full_name", ""))
    ref_sha = str(state.get("head_sha", ""))
    repo_tree = state.get("repo_tree", [])
    commit_summary = state.get("commit_summary", {})
    candidate_paths = resolve_candidate_paths(hints, repo_tree, commit_summary)

    loaded_files = await github.read_files(repo, ref_sha, candidate_paths, max_files=2)

    if not loaded_files and not commit_summary:
        reason = (
            "No repository source files or commit metadata could be retrieved for this run."
        )
        findings = CodeAnalysisOutput(
            status="insufficient_evidence",
            summary=reason,
            affected_files=hints[:5],
            code_causes=[],
            evidence_refs=[],
            insufficient_evidence_reason=reason,
        ).model_dump(mode="json")
        update = record_step(
            state,
            agent_name="code_analysis",
            status="insufficient_evidence",
            summary=reason,
            findings=findings,
            duration_ms=1,
        )
        update.update({"current_node": "code_analysis", "status": INVESTIGATION_STATUS_ANALYZING_CODE})
        return update

    file_blocks = [
        wrap_untrusted_evidence(f"repo_file:{path}", content, max_chars=3500)
        for path, content in loaded_files.items()
    ]
    commit_block = wrap_untrusted_evidence(
        "commit_summary", json.dumps(commit_summary, default=str), max_chars=1500
    )
    log_summary_block = wrap_untrusted_evidence(
        "log_analysis_summary", json.dumps(log_findings, default=str), max_chars=1500
    )

    user_prompt = (
        f"Repository: {repo}@{ref_sha[:7]}\n"
        f"Log Analysis:\n{log_summary_block}\n\n"
        f"Commit Summary:\n{commit_block}\n\n"
        f"Inspected Files:\n{''.join(file_blocks) or 'None retrieved.'}"
    )

    _, update = await run_agent_step(
        state,
        llm=llm,
        agent_name="code_analysis",
        running_status=INVESTIGATION_STATUS_ANALYZING_CODE,
        system_prompt=CODE_ANALYSIS_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        schema=CodeAnalysisOutput,
    )
    return update
