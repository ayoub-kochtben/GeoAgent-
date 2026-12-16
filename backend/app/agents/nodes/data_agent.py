"""Geospatial Data Agent : résout les références de couches et vérifie les préconditions.

Une étape dont les données essentielles manquent est marquée `blocked` avec une
explication ; elle ne sera pas exécutée (pas de résultat trompeur).
"""

from __future__ import annotations

from typing import Any

from langchain_core.runnables import RunnableConfig

from app.agents.state import GeoAgentState, PlanStep
from app.agents.tools.registry import TOOLS

ROLE_LABELS = {
    "buildings": "bâtiments", "roads": "routes", "water": "cours d'eau", "dem": "modèle numérique de terrain (MNT)",
    "satellite": "image satellite (bandes rouge + proche infrarouge)", "landcover": "occupation du sol",
}


def _layer_date(layer: dict[str, Any]) -> str:
    meta = layer.get("source_metadata") or {}
    return str(meta.get("datetime") or meta.get("date") or layer.get("created_at") or "")


def resolve_ref(ref: str | None, layers: list[dict[str, Any]], expected_type: str | None,
                taken: set[str]) -> tuple[str | None, str | None]:
    """Renvoie (layer_id, problème). Rôle suffixé '?' = facultatif ; '#older'/'#newer' pour les périodes."""
    if ref is None:
        return None, None
    optional = ref.endswith("?")
    ref = ref.rstrip("?")
    by_id = {l["id"]: l for l in layers}
    if ref in by_id:
        layer = by_id[ref]
        if expected_type and layer["layer_type"] != expected_type:
            return None, f"La couche « {layer['name']} » n'est pas de type {expected_type}."
        return ref, None
    role, _, order = ref.partition("#")
    candidates = [l for l in layers if l["role"] == role and (expected_type is None or l["layer_type"] == expected_type)]
    if role == "satellite":
        candidates = [l for l in candidates if (l.get("source_metadata") or {}).get("bands")]
    candidates = [l for l in candidates if l["id"] not in taken] or candidates
    if not candidates:
        if optional:
            return None, None
        return None, f"Donnée manquante : {ROLE_LABELS.get(role, role)}."
    candidates.sort(key=_layer_date)
    chosen = candidates[0] if order == "older" else candidates[-1]
    return chosen["id"], None


EXPECTED_TYPES = {
    "layer": None, "target": "vector", "reference": "vector", "dem": "raster", "water": "vector",
    "layer_a": "raster", "layer_b": "raster",
}


def data_agent_node(state: GeoAgentState, config: RunnableConfig) -> dict[str, Any]:
    layers = state.get("available_layers", [])
    has_zone = state.get("study_area") is not None
    plan: list[PlanStep] = []
    missing: list[str] = []
    for step in state.get("execution_plan", []):
        tool = TOOLS[step["tool"]]
        resolved = dict(step["args"])
        problems: list[str] = []
        if tool.needs_zone and not has_zone:
            problems.append("Aucune zone d'étude sélectionnée : dessinez une zone sur la carte.")
        taken: set[str] = set()
        for arg in tool.layer_args:
            expected = EXPECTED_TYPES.get(arg)
            if tool.name in {"ndvi"}:
                expected = "raster"
            if tool.name in {"count_in_zone", "buffer"}:
                expected = "vector"
            layer_id, problem = resolve_ref(resolved.get(arg), layers, expected, taken)
            if problem:
                problems.append(problem)
            resolved[arg] = layer_id
            if layer_id:
                taken.add(layer_id)
        if tool.name == "change_detection" and not problems and resolved.get("layer_a") == resolved.get("layer_b"):
            problems.append("Donnée manquante : deux images satellite de dates différentes sont nécessaires.")
        if problems:
            missing.extend(problems)
            plan.append({**step, "resolved_args": resolved, "status": "blocked", "reason": " ".join(problems)})
        else:
            plan.append({**step, "resolved_args": resolved, "status": "ready"})
    return {"execution_plan": plan, "missing_data": sorted(set(missing))}
