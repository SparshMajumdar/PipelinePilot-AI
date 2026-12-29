from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import httpx
import jwt

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"
MAX_JOB_LOG_BYTES = 2 * 1024 * 1024  # 2 MiB hard cap per job log download
MAX_EXCERPT_CHARS = 4000
MAX_EXCERPT_LINES = 60
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
_ANSI_RE = re.compile(r"\x1B\[[0-?]*[ -/]*[@-~]")
_GH_TS_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d+Z\s*")


class GitHubAppError(RuntimeError):
    """Explicit failure raised for bounded GitHub App API operations."""


@dataclass(slots=True)
class GitHubJobRecord:
    github_job_id: int
    name: str
    status: str
    conclusion: str | None
    html_url: str
    started_at: datetime | None
    completed_at: datetime | None
    steps_summary: list[dict[str, Any]]


def _validate_repo_name(repo_full_name: str) -> str:
    cleaned = repo_full_name.strip()
    if not _REPO_RE.match(cleaned):
        raise GitHubAppError(f"Invalid repository identifier: {repo_full_name!r}")
    return cleaned


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def strip_ansi_and_timestamps(raw_text: str) -> list[str]:
    """Normalize untrusted GitHub Actions log text into clean lines."""
    cleaned = _ANSI_RE.sub("", raw_text).replace("\r\n", "\n").replace("\r", "\n")
    lines: list[str] = []
    for line in cleaned.split("\n"):
        stripped = _GH_TS_RE.sub("", line)
        if stripped:
            lines.append(stripped)
    return lines


def extract_log_excerpt(raw_text: str) -> str:
    """Return a bounded, human-readable failure excerpt from raw job logs."""
    lines = strip_ansi_and_timestamps(raw_text)
    if not lines:
        return ""

    error_indices = [
        idx
        for idx, line in enumerate(lines)
        if "##[error]" in line or "ERR!" in line or "Error:" in line or "FAIL " in line
    ]
    if error_indices:
        first_err = max(0, error_indices[0] - 5)
        window = lines[first_err : first_err + MAX_EXCERPT_LINES]
        if len(window) < 15:
            window = lines[-MAX_EXCERPT_LINES:]
    else:
        window = lines[-MAX_EXCERPT_LINES:]

    joined = "\n".join(window)
    if len(joined) > MAX_EXCERPT_CHARS:
        joined = joined[-MAX_EXCERPT_CHARS:]
    return joined


class GitHubAppClient:
    """Minimal, bounded GitHub App client for reading workflow jobs and logs."""

    def __init__(self, app_id: str, private_key_pem: str, api_base: str = GITHUB_API_BASE) -> None:
        self._app_id = app_id.strip()
        self._private_key_pem = private_key_pem
        self._api_base = api_base.rstrip("/")

    def create_app_jwt(self) -> str:
        now = int(time.time())
        payload = {
            "iat": now - 60,
            "exp": now + 540,
            "iss": self._app_id,
        }
        token = jwt.encode(payload, self._private_key_pem, algorithm="RS256")
        return token if isinstance(token, str) else token.decode("utf-8")

    async def _request_with_retry(
        self,
        client: httpx.AsyncClient,
        method: str,
        url: str,
        headers: dict[str, str],
        max_attempts: int = 3,
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(1, max_attempts + 1):
            try:
                response = await client.request(method, url, headers=headers)
                if response.status_code >= 500 and attempt < max_attempts:
                    await asyncio.sleep(0.5 * attempt)
                    continue
                return response
            except httpx.HTTPError as exc:
                last_exc = exc
                if attempt < max_attempts:
                    await asyncio.sleep(0.5 * attempt)
                    continue
        raise GitHubAppError(f"GitHub API request failed after {max_attempts} attempts: {last_exc}")

    async def get_installation_token(self, client: httpx.AsyncClient, repo_full_name: str) -> str:
        repo = _validate_repo_name(repo_full_name)
        app_jwt = self.create_app_jwt()
        app_headers = {
            "Authorization": f"Bearer {app_jwt}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        inst_resp = await self._request_with_retry(
            client, "GET", f"{self._api_base}/repos/{repo}/installation", app_headers
        )
        if inst_resp.status_code != 200:
            raise GitHubAppError(
                f"Failed to resolve GitHub App installation for {repo} (HTTP {inst_resp.status_code})"
            )

        installation_id = inst_resp.json().get("id")
        if not installation_id:
            raise GitHubAppError(f"GitHub installation response missing id for {repo}")

        token_resp = await self._request_with_retry(
            client,
            "POST",
            f"{self._api_base}/app/installations/{installation_id}/access_tokens",
            app_headers,
        )
        if token_resp.status_code not in (200, 201):
            raise GitHubAppError(
                f"Failed to mint installation token for {repo} (HTTP {token_resp.status_code})"
            )

        token = token_resp.json().get("token")
        if not isinstance(token, str) or not token:
            raise GitHubAppError("GitHub access_tokens response did not contain a token")
        return token

    async def fetch_workflow_jobs(
        self, repo_full_name: str, workflow_run_id: int
    ) -> tuple[str, list[GitHubJobRecord]]:
        repo = _validate_repo_name(repo_full_name)
        async with httpx.AsyncClient(timeout=15.0) as client:
            token = await self.get_installation_token(client, repo)
            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
            jobs_resp = await self._request_with_retry(
                client,
                "GET",
                f"{self._api_base}/repos/{repo}/actions/runs/{workflow_run_id}/jobs?per_page=100",
                headers,
            )
            if jobs_resp.status_code != 200:
                raise GitHubAppError(
                    f"Failed to list jobs for run {workflow_run_id} (HTTP {jobs_resp.status_code})"
                )

            raw_jobs = jobs_resp.json().get("jobs", [])
            records: list[GitHubJobRecord] = []
            for item in raw_jobs:
                steps_raw = item.get("steps") or []
                steps_summary = [
                    {
                        "number": step.get("number"),
                        "name": str(step.get("name", ""))[:200],
                        "status": str(step.get("status", "")),
                        "conclusion": step.get("conclusion"),
                    }
                    for step in steps_raw[:50]
                ]
                records.append(
                    GitHubJobRecord(
                        github_job_id=int(item["id"]),
                        name=str(item.get("name", "unnamed-job"))[:255],
                        status=str(item.get("status", "unknown"))[:40],
                        conclusion=item.get("conclusion"),
                        html_url=str(item.get("html_url", ""))[:2048],
                        started_at=_parse_iso_datetime(item.get("started_at")),
                        completed_at=_parse_iso_datetime(item.get("completed_at")),
                        steps_summary=steps_summary,
                    )
                )
            return token, records

    async def fetch_job_log_text(
        self, repo_full_name: str, job_id: int, installation_token: str
    ) -> str:
        repo = _validate_repo_name(repo_full_name)
        headers = {
            "Authorization": f"Bearer {installation_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        url = f"{self._api_base}/repos/{repo}/actions/jobs/{job_id}/logs"

        async with (
            httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client,
            client.stream("GET", url, headers=headers) as response,
        ):
                if response.status_code != 200:
                    raise GitHubAppError(
                        f"Failed to download logs for job {job_id} (HTTP {response.status_code})"
                    )
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    remaining = MAX_JOB_LOG_BYTES - total
                    if remaining <= 0:
                        break
                    if len(chunk) > remaining:
                        chunks.append(chunk[:remaining])
                        total += remaining
                        break
                    chunks.append(chunk)
                    total += len(chunk)
                return b"".join(chunks).decode("utf-8", errors="replace")
