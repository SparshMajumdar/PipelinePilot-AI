from __future__ import annotations

from typing import Any, TypedDict

INVESTIGATION_STATUS_PENDING = "pending"
INVESTIGATION_STATUS_RUNNING = "running"
INVESTIGATION_STATUS_ANALYZING_LOGS = "analyzing_logs"
INVESTIGATION_STATUS_ANALYZING_CODE = "analyzing_code"
INVESTIGATION_STATUS_ANALYZING_DEPENDENCIES = "analyzing_dependencies"
INVESTIGATION_STATUS_ANALYZING_INFRA = "analyzing_infrastructure"
INVESTIGATION_STATUS_SYNTHESIZING = "synthesizing"
INVESTIGATION_STATUS_COMPLETED = "completed"
INVESTIGATION_STATUS_INSUFFICIENT_EVIDENCE = "insufficient_evidence"
INVESTIGATION_STATUS_FAILED = "failed"
INVESTIGATION_STATUS_WAITING_FOR_LLM = "waiting_for_llm"
INVESTIGATION_STATUS_HUMAN_TRIAGE = "human_triage"

ELIGIBLE_INVESTIGATION_ROUTES = {"category_investigation", "general_investigation"}
ACTIVE_RUNNING_STATES = {
    INVESTIGATION_STATUS_RUNNING,
    INVESTIGATION_STATUS_ANALYZING_LOGS,
    INVESTIGATION_STATUS_ANALYZING_CODE,
    INVESTIGATION_STATUS_ANALYZING_DEPENDENCIES,
    INVESTIGATION_STATUS_ANALYZING_INFRA,
    INVESTIGATION_STATUS_SYNTHESIZING,
}


class InvestigationState(TypedDict, total=False):
    investigation_id: str
    pipeline_run_id: str
    repository_full_name: str
    workflow_run_id: int
    workflow_name: str
    head_branch: str
    head_sha: str
    category: str
    route: str
    classification_confidence: float

    # Evidence inputs
    error_events: list[dict[str, Any]]
    jobs: list[dict[str, Any]]
    log_context: dict[str, Any]
    repo_tree: list[str]
    commit_summary: dict[str, Any]

    # Mutable workflow outputs
    status: str
    current_node: str
    agent_findings: dict[str, Any]
    evidence_references: list[dict[str, Any]]
    step_records: list[dict[str, Any]]
    root_cause_report: dict[str, Any]
    error_message: str | None
    waiting_for_llm: bool
    insufficient_evidence: bool
    run_code_agent: bool
    run_dependency_agent: bool
    run_infra_agent: bool
