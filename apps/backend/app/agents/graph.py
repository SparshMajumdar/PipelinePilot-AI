from __future__ import annotations

from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agents.llm import LLMProvider
from app.agents.nodes.code_agent import code_analysis_node
from app.agents.nodes.dependency_agent import dependency_analysis_node
from app.agents.nodes.infrastructure_agent import infrastructure_analysis_node
from app.agents.nodes.log_agent import log_analysis_node
from app.agents.nodes.root_cause_agent import root_cause_analysis_node
from app.agents.state import INVESTIGATION_STATUS_FAILED, InvestigationState
from app.agents.tools.github_read_tool import GitHubReadOnlyInspector


def _is_aborted(state: InvestigationState) -> bool:
    return bool(state.get("waiting_for_llm")) or state.get("status") == INVESTIGATION_STATUS_FAILED


def _route_after_logs(state: InvestigationState) -> str:
    if _is_aborted(state):
        return END
    if state.get("run_code_agent"):
        return "code_analysis"
    if state.get("run_dependency_agent"):
        return "dependency_analysis"
    if state.get("run_infra_agent"):
        return "infrastructure_analysis"
    return "root_cause_analysis"


def _route_after_code(state: InvestigationState) -> str:
    if _is_aborted(state):
        return END
    if state.get("run_dependency_agent"):
        return "dependency_analysis"
    if state.get("run_infra_agent"):
        return "infrastructure_analysis"
    return "root_cause_analysis"


def _route_after_dependency(state: InvestigationState) -> str:
    if _is_aborted(state):
        return END
    if state.get("run_infra_agent"):
        return "infrastructure_analysis"
    return "root_cause_analysis"


def _route_after_infra(state: InvestigationState) -> str:
    if _is_aborted(state):
        return END
    return "root_cause_analysis"


def build_investigation_graph(
    *,
    llm: LLMProvider,
    github: GitHubReadOnlyInspector,
) -> Any:
    """Compile the stateful LangGraph workflow for read-only CI failure investigation."""
    builder = StateGraph(InvestigationState)

    builder.add_node("log_analysis", partial(log_analysis_node, llm=llm))
    builder.add_node("code_analysis", partial(code_analysis_node, llm=llm, github=github))
    builder.add_node(
        "dependency_analysis", partial(dependency_analysis_node, llm=llm, github=github)
    )
    builder.add_node(
        "infrastructure_analysis", partial(infrastructure_analysis_node, llm=llm, github=github)
    )
    builder.add_node("root_cause_analysis", partial(root_cause_analysis_node, llm=llm))

    builder.add_edge(START, "log_analysis")
    builder.add_conditional_edges("log_analysis", _route_after_logs)
    builder.add_conditional_edges("code_analysis", _route_after_code)
    builder.add_conditional_edges("dependency_analysis", _route_after_dependency)
    builder.add_conditional_edges("infrastructure_analysis", _route_after_infra)
    builder.add_edge("root_cause_analysis", END)

    return builder.compile()
