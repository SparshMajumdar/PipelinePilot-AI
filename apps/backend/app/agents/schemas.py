from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AgentResultStatus = Literal["completed", "insufficient_evidence", "skipped", "failed"]


class EvidenceRef(BaseModel):
    source_type: Literal["loki_log", "error_event", "github_file", "github_commit", "workflow_job"]
    reference: str = Field(min_length=1, max_length=300)
    excerpt: str = Field(default="", max_length=500)


class LogAnalysisOutput(BaseModel):
    status: Literal["completed", "insufficient_evidence"] = "completed"
    summary: str = Field(min_length=1, max_length=1200)
    failed_job: str | None = Field(default=None, max_length=255)
    failed_step: str | None = Field(default=None, max_length=255)
    key_errors: list[str] = Field(default_factory=list, max_length=10)
    failure_patterns: list[str] = Field(default_factory=list, max_length=8)
    affected_files_hint: list[str] = Field(default_factory=list, max_length=15)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list, max_length=10)
    insufficient_evidence_reason: str | None = Field(default=None, max_length=400)


class CodeAnalysisOutput(BaseModel):
    status: Literal["completed", "insufficient_evidence"] = "completed"
    summary: str = Field(min_length=1, max_length=1200)
    affected_files: list[str] = Field(default_factory=list, max_length=15)
    code_causes: list[str] = Field(default_factory=list, max_length=8)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list, max_length=10)
    insufficient_evidence_reason: str | None = Field(default=None, max_length=400)


class DependencyAnalysisOutput(BaseModel):
    status: Literal["completed", "insufficient_evidence"] = "completed"
    summary: str = Field(min_length=1, max_length=1200)
    manifest_files_checked: list[str] = Field(default_factory=list, max_length=10)
    suspect_packages: list[str] = Field(default_factory=list, max_length=15)
    dependency_issues: list[str] = Field(default_factory=list, max_length=8)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list, max_length=10)
    insufficient_evidence_reason: str | None = Field(default=None, max_length=400)


class InfrastructureAnalysisOutput(BaseModel):
    status: Literal["completed", "insufficient_evidence"] = "completed"
    summary: str = Field(min_length=1, max_length=1200)
    infra_files_checked: list[str] = Field(default_factory=list, max_length=10)
    infra_issues: list[str] = Field(default_factory=list, max_length=8)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list, max_length=10)
    insufficient_evidence_reason: str | None = Field(default=None, max_length=400)


class ProposedCodeChange(BaseModel):
    file_path: str = Field(min_length=1, max_length=300)
    original_snippet: str = Field(default="", max_length=1500)
    proposed_snippet: str = Field(min_length=1, max_length=1500)
    rationale: str = Field(min_length=1, max_length=500)


class RootCauseAnalysisOutput(BaseModel):
    status: Literal["completed", "insufficient_evidence"] = "completed"
    root_cause: str = Field(min_length=1, max_length=1000)
    is_confirmed: bool = False
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str = Field(min_length=1, max_length=1500)
    affected_files: list[str] = Field(default_factory=list, max_length=15)
    proposed_changes: list[ProposedCodeChange] = Field(default_factory=list, max_length=5)
    explanation: str = Field(min_length=1, max_length=1500)
    validation_recommendations: list[str] = Field(default_factory=list, max_length=8)
    risks: list[str] = Field(default_factory=list, max_length=8)
    evidence_refs: list[EvidenceRef] = Field(default_factory=list, max_length=12)
    insufficient_evidence_reason: str | None = Field(default=None, max_length=400)
