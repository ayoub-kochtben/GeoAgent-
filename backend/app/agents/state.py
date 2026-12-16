"""État typé partagé par les nœuds LangGraph."""

from __future__ import annotations

import operator
from typing import Annotated, Any, TypedDict


class PlanStep(TypedDict, total=False):
    tool: str
    agent: str
    args: dict[str, Any]
    resolved_args: dict[str, Any]
    status: str  # pending | ready | blocked | done | failed
    reason: str


class ToolOutcome(TypedDict, total=False):
    tool: str
    agent: str
    status: str  # succeeded | failed | skipped
    run_id: str | None
    report_id: str | None
    facts: list[str]
    data: dict[str, Any]
    output_layer_ids: list[str]
    sources: list[dict[str, Any]]
    warnings: list[str]
    error: str | None


class GeoAgentState(TypedDict, total=False):
    user_id: str
    project_id: str
    request_id: str
    conversation_id: str
    user_query: str
    study_area: dict[str, Any] | None
    selected_period: dict[str, str] | None
    available_layers: list[dict[str, Any]]
    previous_results: list[dict[str, Any]]
    execution_plan: list[PlanStep]
    planner: str
    clarification: str | None
    tool_results: Annotated[list[ToolOutcome], operator.add]
    missing_data: Annotated[list[str], operator.add]
    warnings: Annotated[list[str], operator.add]
    recommendations: list[str]
    final_response: dict[str, Any]
    report_id: str | None
    execution_status: str  # planning | executing | needs_clarification | completed | failed
    step_count: int
