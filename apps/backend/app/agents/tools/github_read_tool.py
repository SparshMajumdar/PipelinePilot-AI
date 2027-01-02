from __future__ import annotations

import logging
from typing import Any

from app.config import Settings
from app.services.github_app import GitHubAppClient, GitHubAppError

logger = logging.getLogger(__name__)

MAX_FILE_CHARS = 3500


class GitHubReadOnlyInspector:
    """Strictly read-only GitHub App wrapper for Phase 5 investigation agents."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: GitHubAppClient | None = None
        pem = settings.resolve_private_key_pem()
        if settings.github_app_id and pem:
            self._client = GitHubAppClient(app_id=settings.github_app_id, private_key_pem=pem)

    @property
    def enabled(self) -> bool:
        return self._client is not None

    async def load_repo_context(
        self, repo_full_name: str, ref_sha: str
    ) -> tuple[list[str], dict[str, Any]]:
        if self._client is None:
            return [], {}
        tree: list[str] = []
        commit_summary: dict[str, Any] = {}
        try:
            tree = await self._client.fetch_repository_tree(repo_full_name, ref_sha)
        except GitHubAppError as exc:
            logger.info("Skipping repo tree for %s@%s: %s", repo_full_name, ref_sha[:7], exc)

        try:
            commit_summary = await self._client.fetch_commit_summary(repo_full_name, ref_sha)
        except GitHubAppError as exc:
            logger.info("Skipping commit summary for %s@%s: %s", repo_full_name, ref_sha[:7], exc)
        return tree, commit_summary

    async def read_files(
        self,
        repo_full_name: str,
        ref_sha: str,
        paths: list[str],
        *,
        max_files: int = 3,
    ) -> dict[str, str]:
        if self._client is None or not paths:
            return {}
        loaded: dict[str, str] = {}
        seen: set[str] = set()
        for path in paths:
            clean = path.strip().lstrip("/")
            if not clean or clean in seen:
                continue
            seen.add(clean)
            try:
                content = await self._client.fetch_file_content(repo_full_name, clean, ref_sha)
                loaded[clean] = content[:MAX_FILE_CHARS]
            except GitHubAppError:
                continue
            if len(loaded) >= max_files:
                break
        return loaded


def resolve_candidate_paths(
    hints: list[str], repo_tree: list[str], commit_summary: dict[str, Any]
) -> list[str]:
    """Match hint paths (including runner absolute paths) to actual repo tree paths."""
    tree_set = set(repo_tree)
    candidates: list[str] = []

    for hint in hints:
        norm = hint.replace("\\", "/").strip()
        if norm in tree_set:
            candidates.append(norm)
            continue
        for tree_path in repo_tree:
            if norm.endswith((f"/{tree_path}", tree_path)):
                candidates.append(tree_path)
                break

    for changed in commit_summary.get("changed_files", []):
        fn = str(changed.get("filename", ""))
        if fn and fn in tree_set and fn not in candidates:
            candidates.append(fn)

    return candidates[:6]


def select_dependency_files(repo_tree: list[str]) -> list[str]:
    targets = ("package.json", "requirements.txt", "pyproject.toml", "pnpm-workspace.yaml")
    matches = [
        path
        for path in repo_tree
        if path.endswith(targets) or path in targets
    ]
    return sorted(matches, key=len)[:3]


def select_infra_files(repo_tree: list[str]) -> list[str]:
    matches = [
        path
        for path in repo_tree
        if path.startswith(".github/workflows/")
        or "Dockerfile" in path
        or "docker-compose" in path
    ]
    return sorted(matches, key=len)[:4]
