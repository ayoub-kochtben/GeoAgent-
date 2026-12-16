"""Planning Agent (pistes d'action) et synthèse finale vérifiée.

La réponse est construite à partir des faits calculés. Si un LLM est disponible, il
peut reformuler une courte explication ; tout nombre absent des faits l'invalide
(on revient alors au texte déterministe) — le LLM ne peut pas inventer de résultat.
"""

from __future__ import annotations

import re
from typing import Any

from langchain_core.runnables import RunnableConfig

from app.agents.llm import LLMUnavailable, get_llm
from app.agents.state import GeoAgentState
from app.agents.tools.registry import ToolContext
from app.models import AnalysisRun
from app.services.analysis import summaries

AGENT_LABELS = {
    "orchestrator": "Orchestrateur", "geospatial_data": "Agent données géospatiales",
    "map_analysis": "Agent d'analyse cartographique", "satellite_analysis": "Agent d'analyse satellite",
    "risk_assessment": "Agent d'évaluation des risques", "planning": "Agent de planification",
    "report": "Agent rapport",
}
TOOL_LABELS = {
    "list_layers": "inventaire des couches", "zone_area": "surface de la zone", "count_in_zone": "comptage",
    "features_within_distance": "sélection par distance", "buffer": "zone tampon", "terrain_slope": "pente",
    "search_satellite_scenes": "recherche de scènes", "ndvi": "NDVI", "change_detection": "détection de changements",
    "flood_susceptibility": "susceptibilité aux inondations", "explain_flood": "explication des facteurs",
    "generate_report": "rapport PDF",
}
HELP = ("Bonjour ! Je suis GeoAgent. Sélectionnez une zone sur la carte puis demandez par exemple : "
        "« Quelle est la superficie de la zone ? », « Montre les bâtiments à moins de 500 m de la route », "
        "« Calcule le NDVI », « Évalue la susceptibilité aux inondations » ou « Génère un rapport ».")


def planning_node(state: GeoAgentState, config: RunnableConfig) -> dict[str, Any]:
    ctx: ToolContext = config["configurable"]["tool_context"]
    recs: list[str] = []
    for outcome in state.get("tool_results", []):
        if outcome.get("status") == "succeeded" and outcome.get("run_id"):
            run = ctx.db.get(AnalysisRun, outcome["run_id"])
            if run is not None:
                recs += [r for r in summaries.recommendations(run) if r not in recs]
    if state.get("missing_data"):
        recs.insert(0, "Importer les données manquantes signalées puis relancer la demande.")
    return {"recommendations": recs[:6]}


_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def _numbers(text: str) -> set[str]:
    return {n.replace(",", ".").rstrip("0").rstrip(".") for n in _NUM.findall(text.replace(" ", "").replace(" ", ""))}


def grounded(text: str, facts: list[str]) -> bool:
    allowed = _numbers(" ".join(facts))
    return all(n in allowed for n in _numbers(text))


def synthesis_node(state: GeoAgentState, config: RunnableConfig) -> dict[str, Any]:
    results = state.get("tool_results", [])
    status = state.get("execution_status", "completed")
    if status == "needs_clarification":
        text = state.get("clarification") or "Pouvez-vous préciser votre demande ?"
        return {"final_response": {"text": text, "kind": "clarification", "steps": [], "facts": [], "sources": [],
                                   "warnings": state.get("warnings", []), "missing_data": [], "assumptions": [],
                                   "recommendations": [], "output_layer_ids": [], "run_ids": [],
                                   "report_id": None, "planner": state.get("planner")},
                "execution_status": "needs_clarification"}
    if not results and status == "completed":
        return {"final_response": {"text": HELP, "kind": "help", "steps": [], "facts": [], "sources": [],
                                   "warnings": [], "missing_data": [], "assumptions": [], "recommendations": [],
                                   "output_layer_ids": [], "run_ids": [], "report_id": None,
                                   "planner": state.get("planner")},
                "execution_status": "completed"}

    steps = [{"agent": AGENT_LABELS["orchestrator"], "action": f"plan de {len(results)} étape(s)",
              "status": "succeeded", "detail": state.get("planner")},
             {"agent": AGENT_LABELS["geospatial_data"], "action": "vérification des données",
              "status": "failed" if state.get("missing_data") else "succeeded",
              "detail": "; ".join(state.get("missing_data", [])) or "données disponibles"}]
    facts: list[str] = []
    sources: dict[str, dict[str, Any]] = {}
    warnings = list(state.get("warnings", []))
    outputs: list[str] = []
    run_ids: list[str] = []
    errors: list[str] = []
    for r in results:
        steps.append({"agent": AGENT_LABELS.get(r["agent"], r["agent"]), "action": TOOL_LABELS.get(r["tool"], r["tool"]),
                      "status": r["status"], "detail": r.get("error") or "", "run_id": r.get("run_id")})
        facts += r.get("facts", [])
        for s in r.get("sources", []):
            sources[s.get("layer_id") or s.get("name")] = s
        warnings += [w for w in r.get("warnings", []) if w not in warnings]
        outputs += r.get("output_layer_ids", [])
        if r.get("run_id"):
            run_ids.append(r["run_id"])
        if r["status"] == "failed" and r.get("error"):
            errors.append(f"{TOOL_LABELS.get(r['tool'], r['tool'])} : {r['error']}")
    if state.get("recommendations"):
        steps.append({"agent": AGENT_LABELS["planning"], "action": "pistes d'action", "status": "succeeded",
                      "detail": ""})

    assumptions = []
    if any(r["tool"] == "flood_susceptibility" and r["status"] == "succeeded" for r in results):
        assumptions.append("Pondérations des facteurs = hypothèses de démonstration, modifiables.")
        warnings.append("Estimation indicative de susceptibilité — ne constitue pas une prévision ni une alerte "
                        "officielle. Validation par des données locales et des spécialistes nécessaire.")
    if any(s.get("synthetic") for s in sources.values()):
        warnings.append("Données synthétiques de démonstration : ne décrivent pas le terrain réel.")

    succeeded = [r for r in results if r["status"] == "succeeded"]
    if succeeded:
        text = "Voici les résultats calculés :\n" + "\n".join(f"• {f}" for f in facts)
    else:
        text = "Je n'ai pas pu produire de résultat avec les données disponibles."
    if state.get("missing_data"):
        text += "\n\nDonnées manquantes :\n" + "\n".join(f"• {m}" for m in state["missing_data"])
    if errors:
        text += "\n\nErreurs :\n" + "\n".join(f"• {e}" for e in errors if e not in "".join(state.get("missing_data", [])))

    explanation = None
    from app.core.config import get_settings

    llm = get_llm() if get_settings().llm_explain else None
    if llm is not None and succeeded and facts:
        try:
            data = llm.complete_json(
                "Tu rédiges en français une explication de 2 à 4 phrases des résultats géospatiaux fournis. "
                "Utilise UNIQUEMENT les faits donnés ; n'ajoute aucun chiffre, aucune cause, aucune certitude. "
                "Formulations prudentes (« potentiel », « indicatif »). Réponds en JSON {\"text\": \"...\"}.",
                "<faits>" + "\n".join(facts) + "</faits>\n<question>" + state["user_query"][:1000] + "</question>")
            candidate = str(data.get("text", "")).strip()
            if candidate and grounded(candidate, facts):
                explanation = candidate
            elif candidate:
                warnings.append("Explication du modèle écartée (chiffres non vérifiables).")
        except LLMUnavailable:
            pass

    final = {
        "text": text, "explanation": explanation, "kind": "result" if succeeded else "missing",
        "steps": steps, "facts": facts, "sources": list(sources.values()), "warnings": warnings,
        "missing_data": state.get("missing_data", []), "assumptions": assumptions,
        "recommendations": state.get("recommendations", []), "output_layer_ids": outputs,
        "run_ids": run_ids, "report_id": state.get("report_id"), "planner": state.get("planner"),
    }
    return {"final_response": final, "execution_status": "completed" if succeeded else "failed"}
