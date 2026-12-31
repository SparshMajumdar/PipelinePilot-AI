from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.services.classifier import (
    ClassificationEventInput,
    ClassificationInput,
    DeterministicJEVClassifier,
    JEVClassifierProvider,
)
from app.services.error_extractor import extract_error_events
from app.services.router import route_classification

BENCHMARK_MANIFEST = (
    Path(__file__).resolve().parents[1] / "fixtures" / "benchmark" / "manifest.json"
)


@dataclass(slots=True)
class BenchmarkCaseResult:
    case_id: str
    expected_category: str
    actual_category: str
    expected_route: str
    actual_route: str
    expected_security_finding: bool
    actual_security_finding: bool
    confidence: float
    passed: bool


@dataclass(slots=True)
class BenchmarkReport:
    provider: str
    total_cases: int
    passed_cases: int
    category_accuracy: float
    route_accuracy: float
    mean_confidence: float
    high_threshold: float
    medium_threshold: float
    results: list[BenchmarkCaseResult]


def load_benchmark_manifest() -> list[dict[str, Any]]:
    data = json.loads(BENCHMARK_MANIFEST.read_text(encoding="utf-8"))
    return list(data.get("cases", []))


async def run_jev_benchmark(
    classifier: JEVClassifierProvider | None = None,
) -> BenchmarkReport:
    """Evaluate JEV classification + deterministic routing against the labeled benchmark."""
    settings = get_settings()
    active_classifier = classifier or DeterministicJEVClassifier()
    cases = load_benchmark_manifest()

    results: list[BenchmarkCaseResult] = []
    category_hits = 0
    route_hits = 0
    confidence_sum = 0.0

    for idx, case in enumerate(cases):
        raw_events = extract_error_events(
            str(case["raw_log"]),
            job_name=str(case["job_name"]),
            steps_summary=list(case.get("steps_summary", [])),
        )
        event_inputs = [
            ClassificationEventInput(
                event_id=f"bench-{idx}-{ev_idx}",
                category=ev.category,
                confidence=ev.confidence,
                severity=ev.severity,
                failed_step=ev.failed_step,
                title=ev.title,
                summary=ev.summary,
                metadata_tags=ev.metadata_tags,
            )
            for ev_idx, ev in enumerate(raw_events)
        ]
        classification = await active_classifier.classify(
            ClassificationInput(
                pipeline_run_id=f"benchmark-{case['id']}",
                workflow_name=str(case["workflow_name"]),
                conclusion=str(case.get("conclusion", "failure")),
                events=event_inputs,
            )
        )
        routing = route_classification(
            classification,
            events_count=len(event_inputs),
            high_threshold=settings.jev_high_confidence_threshold,
            medium_threshold=settings.jev_medium_confidence_threshold,
        )

        expected_cat = str(case["expected_category"])
        expected_route = str(case["expected_route"])
        expected_sec = bool(case["expected_security_finding"])

        cat_ok = classification.category == expected_cat
        route_ok = routing.route == expected_route
        sec_ok = classification.security_finding == expected_sec
        if cat_ok:
            category_hits += 1
        if route_ok:
            route_hits += 1
        confidence_sum += classification.confidence

        results.append(
            BenchmarkCaseResult(
                case_id=str(case["id"]),
                expected_category=expected_cat,
                actual_category=classification.category,
                expected_route=expected_route,
                actual_route=routing.route,
                expected_security_finding=expected_sec,
                actual_security_finding=classification.security_finding,
                confidence=classification.confidence,
                passed=cat_ok and route_ok and sec_ok,
            )
        )

    total = len(results)
    passed = sum(1 for r in results if r.passed)
    provider_name = getattr(active_classifier, "provider_name", "jev-classifier")
    return BenchmarkReport(
        provider=str(provider_name),
        total_cases=total,
        passed_cases=passed,
        category_accuracy=round(category_hits / total, 4) if total else 0.0,
        route_accuracy=round(route_hits / total, 4) if total else 0.0,
        mean_confidence=round(confidence_sum / total, 4) if total else 0.0,
        high_threshold=settings.jev_high_confidence_threshold,
        medium_threshold=settings.jev_medium_confidence_threshold,
        results=results,
    )
