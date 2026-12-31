from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.services.classifier import ClassificationOutput

RouteName = Literal["category_investigation", "general_investigation", "human_triage"]


@dataclass(frozen=True, slots=True)
class RoutingDecision:
    route: RouteName
    reason: str
    investigation_state: str
    threshold_applied: dict[str, float]
    requires_human_triage: bool


def route_classification(
    classification: ClassificationOutput,
    *,
    events_count: int,
    high_threshold: float = 0.80,
    medium_threshold: float = 0.50,
) -> RoutingDecision:
    """Apply deterministic policy thresholds independently of LLM reasoning."""
    thresholds = {"high": high_threshold, "medium": medium_threshold}

    if classification.security_finding or classification.category == "security_finding":
        return RoutingDecision(
            route="human_triage",
            reason="Security signal or credential exposure detected; escalated to human triage.",
            investigation_state="human_triage",
            threshold_applied=thresholds,
            requires_human_triage=True,
        )

    if events_count <= 0:
        return RoutingDecision(
            route="human_triage",
            reason="No structured error events extracted; escalated to human triage.",
            investigation_state="human_triage",
            threshold_applied=thresholds,
            requires_human_triage=True,
        )

    if classification.category == "unknown_failure":
        if classification.confidence >= medium_threshold:
            return RoutingDecision(
                route="general_investigation",
                reason=(
                    f"Unknown failure category with confidence {classification.confidence:.2f} "
                    f">= {medium_threshold:.2f}; routed to general investigation."
                ),
                investigation_state="routed_general",
                threshold_applied=thresholds,
                requires_human_triage=False,
            )
        return RoutingDecision(
            route="human_triage",
            reason=(
                f"Unknown failure category with low confidence {classification.confidence:.2f} "
                f"< {medium_threshold:.2f}; escalated to human triage."
            ),
            investigation_state="human_triage",
            threshold_applied=thresholds,
            requires_human_triage=True,
        )

    if classification.confidence >= high_threshold:
        return RoutingDecision(
            route="category_investigation",
            reason=(
                f"Confidence {classification.confidence:.2f} >= {high_threshold:.2f} for "
                f"{classification.category}; routed to category investigation."
            ),
            investigation_state="routed_category",
            threshold_applied=thresholds,
            requires_human_triage=False,
        )

    if classification.confidence >= medium_threshold:
        return RoutingDecision(
            route="general_investigation",
            reason=(
                f"Confidence {classification.confidence:.2f} between {medium_threshold:.2f} "
                f"and {high_threshold:.2f}; routed to general investigation."
            ),
            investigation_state="routed_general",
            threshold_applied=thresholds,
            requires_human_triage=False,
        )

    return RoutingDecision(
        route="human_triage",
        reason=(
            f"Confidence {classification.confidence:.2f} < {medium_threshold:.2f}; "
            "escalated to human triage."
        ),
        investigation_state="human_triage",
        threshold_applied=thresholds,
        requires_human_triage=True,
    )
