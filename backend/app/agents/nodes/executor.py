"""Exécution des étapes prêtes par l'agent spécialisé responsable (Map, Satellite, Risk, Report).

Les agents spécialisés ne sont pas des LLM autonomes : ce sont des dispatchers vers
des outils typés et déterministes. Limite d'étapes appliquée ici.
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.agents.state import GeoAgentState, ToolOutcome
from app.agents.tools.registry import TOOLS, ToolContext
from app.core.config import get_settings
from app.services.geospatial.vector import GeoToolError

logger = logging.getLogger("geoagent.executor")


def executor_node(state: GeoAgentState, config: RunnableConfig) -> dict[str, Any]:
    ctx: ToolContext = config["configurable"]["tool_context"]
    max_steps = get_settings().agent_max_steps
    outcomes: list[ToolOutcome] = []
    warnings: list[str] = []
    report_id = state.get("report_id")
    count = state.get("step_count", 0)
    plan = []
    for step in state.get("execution_plan", []):
        tool = TOOLS[step["tool"]]
        if step.get("status") != "ready":
            outcomes.append({"tool": tool.name, "agent": tool.agent, "status": "skipped", "error": step.get("reason"),
                             "facts": [], "data": {}, "output_layer_ids": [], "sources": [], "warnings": []})
            plan.append(step)
            continue
        if count >= max_steps:
            warnings.append(f"Limite de {max_steps} étapes atteinte : étapes restantes non exécutées.")
            plan.append({**step, "status": "blocked", "reason": "limite d'étapes"})
            continue
        count += 1
        try:
            args = tool.args_model.model_validate(step["resolved_args"])
            result = tool.handler(ctx, args)
        except GeoToolError as exc:
            result = {"status": "failed", "error": str(exc)}
        except Exception:
            logger.exception("Outil %s en échec", tool.name)
            result = {"status": "failed", "error": "Erreur interne de l'outil."}
        outcome: ToolOutcome = {"tool": tool.name, "agent": tool.agent, "status": result.get("status", "failed"),
                                "run_id": result.get("run_id"), "report_id": result.get("report_id"),
                                "facts": result.get("facts", []), "data": result.get("data", {}),
                                "output_layer_ids": result.get("output_layer_ids", []),
                                "sources": result.get("sources", []), "warnings": result.get("warnings", []),
                                "error": result.get("error")}
        if outcome.get("report_id"):
            report_id = outcome["report_id"]
        outcomes.append(outcome)
        plan.append({**step, "status": "done" if outcome["status"] == "succeeded" else "failed"})
    return {"tool_results": outcomes, "execution_plan": plan, "warnings": warnings, "report_id": report_id,
            "step_count": count}
