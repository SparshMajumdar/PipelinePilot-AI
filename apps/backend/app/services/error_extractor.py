from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from app.services.log_normalizer import compute_error_fingerprint, normalize_log_lines

MAX_EVENTS_PER_JOB = 5
MAX_EVIDENCE_LINES = 12


@dataclass(slots=True)
class ExtractedErrorEvent:
    category: str
    confidence: float
    severity: str
    fingerprint: str
    failed_step: str | None
    title: str
    summary: str
    evidence_lines: list[dict[str, Any]] = field(default_factory=list)
    metadata_tags: dict[str, Any] = field(default_factory=dict)
    loki_reference: str | None = None


@dataclass(frozen=True, slots=True)
class _ErrorRule:
    category: str
    tool: str
    confidence: float
    severity: str
    pattern: re.Pattern[str]


_RULES: tuple[_ErrorRule, ...] = (
    _ErrorRule(
        category="lint_error",
        tool="eslint",
        confidence=0.92,
        severity="error",
        pattern=re.compile(
            r"(?:eslint|@typescript-eslint/|Parsing error:|✖ \d+ problems?)", re.IGNORECASE
        ),
    ),
    _ErrorRule(
        category="type_error",
        tool="typescript",
        confidence=0.94,
        severity="error",
        pattern=re.compile(r"error TS\d+:|tsc --noEmit|Type '.*' is not assignable"),
    ),
    _ErrorRule(
        category="test_failure",
        tool="test-runner",
        confidence=0.90,
        severity="error",
        pattern=re.compile(
            r"(?:^\s*FAIL\s+\S+|AssertionError|expect\(.*\)\.to|Tests:\s+\d+\s+failed|not ok \d+)"
        ),
    ),
    _ErrorRule(
        category="migration_error",
        tool="postgres",
        confidence=0.88,
        severity="critical",
        pattern=re.compile(
            r"(?:alembic\.util|psycopg\.|OperationalError|relation \".*\" does not exist|ECONNREFUSED.*5432)"
        ),
    ),
    _ErrorRule(
        category="docker_error",
        tool="docker",
        confidence=0.88,
        severity="error",
        pattern=re.compile(
            r"(?:failed to solve|ERROR \[.*\]|COPY failed|pull access denied|docker compose.*failed|Error response from daemon|failed to bind host port|address already in use)"
        ),
    ),
    _ErrorRule(
        category="dependency_error",
        tool="npm",
        confidence=0.89,
        severity="error",
        pattern=re.compile(
            r"(?:npm ERR!|ERESOLVE|ETARGET|Cannot find module ['\"]|Module not found:)"
        ),
    ),
    _ErrorRule(
        category="build_error",
        tool="build",
        confidence=0.84,
        severity="error",
        pattern=re.compile(r"(?:Failed to compile|Build error occurred|next build.*failed)"),
    ),
    _ErrorRule(
        category="permission_error",
        tool="github-actions",
        confidence=0.86,
        severity="error",
        pattern=re.compile(
            r"(?:EACCES|Permission denied|Resource not accessible by integration|403 Forbidden)"
        ),
    ),
    _ErrorRule(
        category="runtime_timeout",
        tool="github-actions",
        confidence=0.90,
        severity="critical",
        pattern=re.compile(
            r"(?:exceeded the maximum execution time|ETIMEDOUT|TimeoutError|timed out)"
        ),
    ),
)

_FILE_LINE_RE = re.compile(r"([A-Za-z0-9_./-]+\.[A-Za-z0-9]{1,8})(?::(\d+)(?::(\d+))?)?")
_EXIT_CODE_RE = re.compile(r"Process completed with exit code (\d+)")
_RULE_ID_RE = re.compile(r"\s([@a-z0-9-]+/[a-z0-9-]+|no-[a-z-]+)\s*$")


def _detect_failed_step(steps_summary: list[dict[str, Any]]) -> str | None:
    for step in steps_summary:
        if (step.get("conclusion") or "").lower() in {"failure", "timed_out", "cancelled"}:
            name = step.get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()[:255]
    return None


def _collect_evidence(lines: list[str], center_idx: int) -> list[dict[str, Any]]:
    start = max(0, center_idx - 2)
    end = min(len(lines), start + MAX_EVIDENCE_LINES)
    return [
        {"line_number": idx + 1, "text": lines[idx][:500]}
        for idx in range(start, end)
    ]


def _extract_metadata(lines: list[str], match_idx: int, tool: str) -> dict[str, Any]:
    tags: dict[str, Any] = {"tool": tool}
    search_window = lines[max(0, match_idx - 2) : min(len(lines), match_idx + 4)]
    for line in search_window:
        if "file_path" not in tags:
            file_match = _FILE_LINE_RE.search(line)
            if file_match and "/" in file_match.group(1):
                tags["file_path"] = file_match.group(1)
                if file_match.group(2):
                    tags["line"] = int(file_match.group(2))
        if "rule_id" not in tags:
            rule_match = _RULE_ID_RE.search(line)
            if rule_match:
                tags["rule_id"] = rule_match.group(1)

    for line in lines[-15:]:
        exit_match = _EXIT_CODE_RE.search(line)
        if exit_match:
            tags["exit_code"] = int(exit_match.group(1))
            break
    return tags


def extract_error_events(
    raw_text: str,
    *,
    job_name: str,
    steps_summary: list[dict[str, Any]] | None = None,
    loki_reference: str | None = None,
) -> list[ExtractedErrorEvent]:
    """Deterministically extract bounded, redacted error events from untrusted job logs."""
    lines = normalize_log_lines(raw_text)
    failed_step = _detect_failed_step(steps_summary or [])
    if not lines:
        title = f"Job '{job_name}' failed with empty log output"
        return [
            ExtractedErrorEvent(
                category="unknown_failure",
                confidence=0.35,
                severity="error",
                fingerprint=compute_error_fingerprint("unknown_failure", job_name, title),
                failed_step=failed_step,
                title=title[:255],
                summary="No log lines were captured for this failed job.",
                evidence_lines=[],
                metadata_tags={"tool": "github-actions"},
                loki_reference=loki_reference,
            )
        ]

    events: list[ExtractedErrorEvent] = []
    seen_fingerprints: set[str] = set()

    for idx, line in enumerate(lines):
        for rule in _RULES:
            if not rule.pattern.search(line):
                continue
            title = line.replace("##[error]", "").strip()[:255]
            if not title:
                continue
            fp = compute_error_fingerprint(rule.category, job_name, title)
            if fp in seen_fingerprints:
                continue
            seen_fingerprints.add(fp)
            evidence = _collect_evidence(lines, idx)
            summary_lines = [entry["text"] for entry in evidence[:5]]
            events.append(
                ExtractedErrorEvent(
                    category=rule.category,
                    confidence=rule.confidence,
                    severity=rule.severity,
                    fingerprint=fp,
                    failed_step=failed_step,
                    title=title,
                    summary="\n".join(summary_lines)[:1000],
                    evidence_lines=evidence,
                    metadata_tags=_extract_metadata(lines, idx, rule.tool),
                    loki_reference=loki_reference,
                )
            )
            if len(events) >= MAX_EVENTS_PER_JOB:
                return events
            break

    if not events:
        gh_errors = [
            (idx, ln) for idx, ln in enumerate(lines) if "##[error]" in ln
        ]
        anchor_idx, anchor_line = gh_errors[0] if gh_errors else (max(0, len(lines) - 1), lines[-1])
        title = anchor_line.replace("##[error]", "").strip()[:255] or f"{job_name} failed"
        evidence = _collect_evidence(lines, anchor_idx)
        events.append(
            ExtractedErrorEvent(
                category="unknown_failure",
                confidence=0.45,
                severity="error",
                fingerprint=compute_error_fingerprint("unknown_failure", job_name, title),
                failed_step=failed_step,
                title=title,
                summary="\n".join(entry["text"] for entry in evidence[:6])[:1000],
                evidence_lines=evidence,
                metadata_tags=_extract_metadata(lines, anchor_idx, "github-actions"),
                loki_reference=loki_reference,
            )
        )

    return events
