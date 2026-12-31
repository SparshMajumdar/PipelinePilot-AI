from __future__ import annotations

import hashlib
import re

MAX_EXCERPT_CHARS = 4000
MAX_EXCERPT_LINES = 60

_ANSI_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")
_GH_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z\s*")

# Secret redaction patterns (applied before persisting excerpts or pushing to Loki)
_GH_TOKEN_RE = re.compile(r"\b(?:ghp|gho|ghs|ghu|ghr)_[A-Za-z0-9_]{12,}\b|\bgithub_pat_[A-Za-z0-9_]{16,}\b")
_OPENAI_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")
_AUTH_HEADER_RE = re.compile(r"(?i)(authorization\s*[:=]\s*(?:bearer|basic|token)\s+)[^\s\"']+")
_URL_CREDS_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^:\s/@]+):([^@\s/]+)@")
_ENV_SECRET_RE = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:PASSWORD|SECRET|TOKEN|API_KEY|PRIVATE_KEY)[A-Z0-9_]*)\s*=\s*([^\s\"']+|\"[^\"]*\"|'[^']*')"
)

# Fingerprint normalization patterns
_FP_HEX_RE = re.compile(r"\b[0-9a-f]{7,64}\b", re.IGNORECASE)
_FP_NUM_RE = re.compile(r"\b\d+\b")
_FP_SPACE_RE = re.compile(r"\s+")


def redact_secrets(text: str) -> str:
    """Redact common tokens, credentials, and secret assignments from untrusted log text."""
    redacted = _GH_TOKEN_RE.sub("[REDACTED_GH_TOKEN]", text)
    redacted = _OPENAI_KEY_RE.sub("[REDACTED_API_KEY]", redacted)
    redacted = _AUTH_HEADER_RE.sub(r"\1[REDACTED]", redacted)
    redacted = _URL_CREDS_RE.sub(r"\1\2:[REDACTED]@", redacted)
    redacted = _ENV_SECRET_RE.sub(r"\1=[REDACTED]", redacted)
    return redacted


def normalize_log_lines(raw_text: str) -> list[str]:
    """Strip ANSI escapes and GitHub timestamps, and redact secrets line-by-line."""
    cleaned = _ANSI_RE.sub("", raw_text).replace("\r\n", "\n").replace("\r", "\n")
    lines: list[str] = []
    for line in cleaned.split("\n"):
        stripped = _GH_TS_RE.sub("", line)
        if stripped:
            lines.append(redact_secrets(stripped))
    return lines


def extract_bounded_excerpt(
    raw_text: str,
    *,
    max_lines: int = MAX_EXCERPT_LINES,
    max_chars: int = MAX_EXCERPT_CHARS,
) -> str:
    """Return a bounded, redacted failure excerpt from raw job logs."""
    lines = normalize_log_lines(raw_text)
    if not lines:
        return ""

    error_indices = [
        idx
        for idx, line in enumerate(lines)
        if "##[error]" in line
        or "ERR!" in line
        or "Error:" in line
        or "FAIL " in line
        or "error TS" in line
    ]
    if error_indices:
        first_err = max(0, error_indices[0] - 5)
        window = lines[first_err : first_err + max_lines]
        if len(window) < 15:
            window = lines[-max_lines:]
    else:
        window = lines[-max_lines:]

    joined = "\n".join(window)
    if len(joined) > max_chars:
        joined = joined[-max_chars:]
    return joined


def compute_error_fingerprint(category: str, job_name: str, title: str) -> str:
    """Compute a deterministic SHA-256 fingerprint across variable run metadata."""
    normalized_title = _FP_HEX_RE.sub("<hex>", title.lower())
    normalized_title = _FP_NUM_RE.sub("<n>", normalized_title)
    normalized_title = _FP_SPACE_RE.sub(" ", normalized_title).strip()
    canonical = f"{category.lower()}|{job_name.lower().strip()}|{normalized_title}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
