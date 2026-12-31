from __future__ import annotations

import json

from app.main import app
from app.services.error_extractor import extract_error_events
from app.services.fixture_replay import list_fixtures, load_fixture
from app.services.log_normalizer import (
    compute_error_fingerprint,
    extract_bounded_excerpt,
    normalize_log_lines,
    redact_secrets,
)


def test_secret_redaction() -> None:
    sample = (
        "token ghp_1234567890abcdef123456 "
        "Authorization: Bearer supersecretjwt "
        "postgresql://admin:hunter2@localhost:5432/db "
        "POSTGRES_PASSWORD=mysecret"
    )
    redacted = redact_secrets(sample)
    assert "ghp_1234567890abcdef123456" not in redacted
    assert "supersecretjwt" not in redacted
    assert "hunter2" not in redacted
    assert "mysecret" not in redacted
    assert "[REDACTED_GH_TOKEN]" in redacted
    assert "admin:[REDACTED]@localhost:5432/db" in redacted
    assert "POSTGRES_PASSWORD=[REDACTED]" in redacted


def test_log_normalization_and_excerpt() -> None:
    raw = (
        "2026-12-30T14:10:01.123Z \x1b[31mERROR:\x1b[39m token=ghp_abcdef1234567890\n"
        "2026-12-30T14:10:02.000Z ##[error]Process completed with exit code 1.\n"
    )
    lines = normalize_log_lines(raw)
    assert len(lines) == 2
    assert lines[0].startswith("ERROR:")
    assert "ghp_abcdef1234567890" not in lines[0]

    excerpt = extract_bounded_excerpt(raw)
    assert "Process completed with exit code 1." in excerpt
    assert "ghp_abcdef1234567890" not in excerpt


def test_fingerprint_is_deterministic_across_variable_numbers() -> None:
    fp1 = compute_error_fingerprint("lint_error", "lint", "src/a.js line 42 commit a1b2c3d")
    fp2 = compute_error_fingerprint("lint_error", "lint", "src/a.js line 99 commit f0e1d2c")
    assert fp1 == fp2
    assert len(fp1) == 64


def test_replay_fixtures_extract_expected_error_events() -> None:
    fixtures = {f.name: f for f in list_fixtures()}
    expected_categories = {
        "eslint_failure": "lint_error",
        "jest_test_failure": "test_failure",
        "docker_build_failure": "dependency_error",
        "postgres_migration_failure": "migration_error",
    }
    assert set(expected_categories).issubset(fixtures.keys())

    for name, expected_cat in expected_categories.items():
        data = load_fixture(name)
        events = extract_error_events(
            data["raw_log"],
            job_name=data["job"]["name"],
            steps_summary=data["job"]["steps_summary"],
            loki_reference=f'{{service="pipelinepilot-github",fixture="{name}"}}',
        )
        assert events, f"Expected at least one event for {name}"
        categories = {ev.category for ev in events}
        assert expected_cat in categories, f"{name} extracted {categories}, expected {expected_cat}"
        serialized = json.dumps([ev.evidence_lines for ev in events])
        assert "ghp_fakefixturetoken" not in serialized
        assert "supersecretpass123" not in serialized


def test_openapi_exposes_phase3_routes() -> None:
    paths = app.openapi()["paths"]
    for route in (
        "/api/webhooks/github",
        "/api/pipelines",
        "/api/pipelines/{pipeline_id}",
        "/api/pipelines/{pipeline_id}/logs/{job_id}",
        "/api/pipelines/{pipeline_id}/sync",
        "/api/dashboard/metrics",
        "/api/error-events",
        "/api/fixtures",
        "/api/fixtures/{fixture_name}/replay",
        "/api/retention/purge",
    ):
        assert route in paths
