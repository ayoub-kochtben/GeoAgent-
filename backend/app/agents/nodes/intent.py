"""Analyseur d'intentions à règles (FR/EN) — mode sans LLM et filet de sécurité.

Produit le même format de plan que le LLM : [{"tool": ..., "args": {...}}].
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

ROLE_WORDS = {
    "buildings": ["batiment", "building", "maison", "bati", "construction", "logement"],
    "roads": ["route", "road", "rue", "street", "voie", "autoroute", "chemin"],
    "water": ["riviere", "river", "oued", "wadi", "cours d'eau", "canal", "stream"],
}


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _has(q: str, *words: str) -> bool:
    return any(w in q for w in words)


def _distance(q: str) -> float | None:
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(km|kilometres?|kilometers?|m\b|metres?|meters?|mètres?)", q)
    if not m:
        return None
    value = float(m.group(1).replace(",", "."))
    return value * 1000 if m.group(2).startswith("k") else value


def _roles_in_order(q: str) -> list[str]:
    found: list[tuple[int, str]] = []
    for role, words in ROLE_WORDS.items():
        positions = [q.find(w) for w in words if w in q]
        if positions:
            found.append((min(positions), role))
    return [r for _, r in sorted(found)]


def parse(query: str) -> dict[str, Any]:
    """Renvoie {"steps": [...], "clarification": str | None, "smalltalk": bool}."""
    q = norm(query)
    steps: list[dict[str, Any]] = []
    clarification: str | None = None

    wants_layers = _has(q, "couche", "layer", "donnees disponibles", "quelles donnees")

    if _has(q, "superficie", "surface", "aire ", "area", "perimetre", "perimeter", "taille de la zone"):
        steps.append({"tool": "zone_area", "args": {}})

    dist = _distance(q)
    roles = _roles_in_order(q)
    near = _has(q, "moins de", "within", "proche", "autour", "near", "a proximite", "distance")
    if _has(q, "buffer", "tampon"):
        if dist is None:
            clarification = "Quelle distance de zone tampon souhaitez-vous (en mètres) ?"
        else:
            steps.append({"tool": "buffer", "args": {"layer": roles[0] if roles else "roads", "distance_m": dist}})
    elif near and len(roles) >= 2:
        if dist is None:
            clarification = "À quelle distance maximale (en mètres) dois-je sélectionner les entités ?"
        else:
            steps.append({"tool": "features_within_distance",
                          "args": {"target": roles[0], "reference": roles[1], "distance_m": dist}})
    elif _has(q, "combien", "nombre", "count", "how many", "densite", "density", "compte"):
        steps.append({"tool": "count_in_zone", "args": {"layer": roles[0] if roles else "buildings"}})

    if _has(q, "pente", "slope", "relief") and not _has(q, "inondation", "flood"):
        steps.append({"tool": "terrain_slope", "args": {}})

    explain = _has(q, "explique", "pourquoi", "explain", "why", "facteurs")
    if _has(q, "inondation", "flood", "submersion", "crue", "susceptibilit"):
        if explain and not _has(q, "evalue", "calcule", "analyse", "identifie", "assess", "compute"):
            steps.append({"tool": "explain_flood", "args": {}})
        else:
            steps.append({"tool": "flood_susceptibility", "args": {}})
    elif explain and _has(q, "elevee", "high", "classee", "classe"):
        steps.append({"tool": "explain_flood", "args": {}})

    if _has(q, "compare", "comparaison", "changement", "change", "evolution", "deux periodes", "two dates"):
        steps.append({"tool": "change_detection", "args": {}})
    elif _has(q, "ndvi", "vegetation", "vegetal"):
        steps.append({"tool": "ndvi", "args": {}})

    if _has(q, "scene", "image satellite", "images satellite", "sentinel") and _has(
            q, "cherche", "recherche", "search", "disponible", "trouve", "liste", "find"):
        steps.append({"tool": "search_satellite_scenes", "args": {}})

    if _has(q, "rapport", "report", "pdf"):
        steps.append({"tool": "generate_report", "args": {}})

    if wants_layers and not steps and clarification is None:
        steps.append({"tool": "list_layers", "args": {}})

    smalltalk = not steps and clarification is None and (
        len(q.split()) <= 4 and _has(q, "bonjour", "salut", "hello", "hi", "merci", "thanks", "aide", "help"))
    if not steps and clarification is None and not smalltalk:
        clarification = ("Je n'ai pas identifié d'analyse précise. Souhaitez-vous : la superficie de la zone, "
                         "un comptage d'entités, une sélection par distance, la pente, le NDVI, une comparaison de "
                         "deux périodes, la susceptibilité aux inondations ou un rapport ?")
    return {"steps": steps, "clarification": clarification, "smalltalk": smalltalk}
