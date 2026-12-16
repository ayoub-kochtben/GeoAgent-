"""Graphe LangGraph de GeoAgent.

orchestrator ─┬─(clarification / aide)──────────────────────────► synthesis ─► END
              └─► data_agent ─► executor (Map/Satellite/Risk/Report) ─► planning ─► synthesis ─► END
"""

from __future__ import annotations

import time
import uuid
from functools import lru_cache
from typing import Any

from langgraph.graph import END, START, StateGraph
from shapely.geometry import mapping
from sqlalchemy.orm import Session

from app.agents.nodes.data_agent import data_agent_node
from app.agents.nodes.executor import executor_node
from app.agents.nodes.orchestrator import orchestrator_node
from app.agents.nodes.synthesis import planning_node, synthesis_node
from app.agents.state import GeoAgentState
from app.agents.tools.registry import ToolContext
from app.models import AnalysisRun, DataLayer, Project, User
from app.services.analysis import summaries


def _route_after_orchestrator(state: GeoAgentState) -> str:
    return "data_agent" if state.get("execution_status") == "executing" else "synthesis"


@lru_cache
def build_graph() -> Any:
    g = StateGraph(GeoAgentState)
    g.add_node("orchestrator", orchestrator_node)
    g.add_node("data_agent", data_agent_node)
    g.add_node("executor", executor_node)
    g.add_node("planning", planning_node)
    g.add_node("synthesis", synthesis_node)
    g.add_edge(START, "orchestrator")
    g.add_conditional_edges("orchestrator", _route_after_orchestrator, ["data_agent", "synthesis"])
    g.add_edge("data_agent", "executor")
    g.add_edge("executor", "planning")
    g.add_edge("planning", "synthesis")
    g.add_edge("synthesis", END)
    return g.compile()


def layer_context(layer: DataLayer) -> dict[str, Any]:
    return {"id": layer.id, "name": layer.name, "layer_type": layer.layer_type, "role": layer.role,
            "source_metadata": {k: v for k, v in (layer.source_metadata or {}).items()
                                if k in {"bands", "datetime", "date", "synthetic", "band_count"}},
            "created_at": layer.created_at.isoformat() if layer.created_at else None}


def run_agent(db: Session, project: Project, user: User, query: str, conversation_id: str,
              period: dict[str, str] | None = None) -> dict[str, Any]:
    """Point d'entrée : contexte minimal (projet, zone, couches, résultats récents) → réponse vérifiée."""
    started = time.monotonic()
    layers = db.query(DataLayer).filter(DataLayer.project_id == project.id).order_by(DataLayer.created_at).all()
    recent = (db.query(AnalysisRun).filter(AnalysisRun.project_id == project.id, AnalysisRun.status == "succeeded")
              .order_by(AnalysisRun.created_at.desc()).limit(3).all())
    state: GeoAgentState = {
        "user_id": user.id, "project_id": project.id, "request_id": uuid.uuid4().hex,
        "conversation_id": conversation_id, "user_query": query[:4000],
        "study_area": mapping(project.study_area_geometry) if project.study_area_geometry is not None else None,
        "selected_period": period,
        "available_layers": [layer_context(l) for l in layers],
        "previous_results": [{"run_id": r.id, "type": r.analysis_type, "faits": summaries.facts(r)[:3]} for r in recent],
        "execution_plan": [], "tool_results": [], "missing_data": [], "warnings": [], "step_count": 0,
        "execution_status": "planning", "report_id": None,
    }
    ctx = ToolContext(db=db, project=project, user=user, question=query)
    final_state = build_graph().invoke(state, config={"configurable": {"tool_context": ctx}, "recursion_limit": 12})
    response = dict(final_state["final_response"])
    response["request_id"] = state["request_id"]
    response["execution_status"] = final_state.get("execution_status")
    response["duration_s"] = round(time.monotonic() - started, 2)
    response["plan"] = [{"tool": s["tool"], "agent": s["agent"], "status": s.get("status"), "reason": s.get("reason")}
                        for s in final_state.get("execution_plan", [])]
    return response
