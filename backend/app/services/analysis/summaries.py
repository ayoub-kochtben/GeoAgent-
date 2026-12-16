"""Faits textuels et pistes d'action dérivés *uniquement* des résultats calculés.

Partagés par l'assistant (synthèse), le Planning Agent et le rapport PDF : aucun
chiffre n'est produit ici qui ne figure déjà dans `run.result`.
"""

from __future__ import annotations

from typing import Any

from app.models import AnalysisRun

TYPE_LABELS = {
    "vector": "Analyse vectorielle",
    "terrain": "Analyse de terrain",
    "ndvi": "Indice de végétation NDVI",
    "change-detection": "Détection de changements potentiels",
    "flood-susceptibility": "Susceptibilité indicative aux inondations",
}
OP_LABELS = {
    "area": "Surface et périmètre", "distance": "Distance", "buffer": "Zone tampon",
    "intersection": "Intersection", "union": "Union", "difference": "Différence", "count": "Comptage et densité",
    "clip": "Découpage", "within_distance": "Sélection par distance", "validate": "Validation des géométries",
}


def fmt(v: Any, unit: str = "", digits: int = 2) -> str:
    if v is None:
        return "n/d"
    if isinstance(v, float):
        s = f"{v:,.{digits}f}".replace(",", " ").replace(".", ",")
    else:
        s = f"{v:,}".replace(",", " ") if isinstance(v, int) else str(v)
    return f"{s} {unit}".strip()


def run_title(run: AnalysisRun) -> str:
    base = TYPE_LABELS.get(run.analysis_type, run.analysis_type)
    op = run.parameters.get("operation")
    return f"{base} — {OP_LABELS.get(op, op)}" if op else base


def facts(run: AnalysisRun) -> list[str]:
    r: dict[str, Any] = run.result or {}
    t = run.analysis_type
    out: list[str] = []
    if run.status != "succeeded":
        return [f"Statut : {run.status}. {run.error_message or ''}".strip()]
    if t == "vector":
        op = r.get("operation")
        crs = r.get("metric_crs")
        if op == "area":
            out.append(f"Surface : {fmt(r['area_km2'], 'km²', 3)} ({fmt(r['area_ha'], 'ha')}), "
                       f"périmètre : {fmt(r['perimeter_m'] / 1000, 'km', 2)}.")
        elif op == "distance":
            out.append(f"Distance minimale : {fmt(r['distance_m'], 'm', 1)}.")
        elif op == "buffer":
            out.append(f"Zone tampon de {fmt(r['distance_m'], 'm', 0)} : {fmt(r['buffer_area_km2'], 'km²', 3)}.")
        elif op == "count":
            out.append(f"{fmt(r['count'])} entité(s) « {r.get('layer')} » dans la zone "
                       f"({fmt(r['zone_area_km2'], 'km²', 3)}), soit {fmt(r['density_per_km2'], '/km²', 1)}.")
        elif op == "within_distance":
            out.append(f"{fmt(r['selected_count'])} entité(s) sur {fmt(r['total_count'])} de « {r.get('target_layer')} » "
                       f"à moins de {fmt(r['distance_m'], 'm', 0)}.")
        elif op in {"intersection", "union", "difference", "clip"}:
            out.append(f"{OP_LABELS[op]} : {fmt(r.get('feature_count'))} entité(s) en sortie"
                       + (f", {fmt(r['area_km2'], 'km²', 3)}." if r.get("area_km2") is not None else "."))
        elif op == "validate":
            out.append(f"{fmt(r['invalid_count'])} géométrie(s) invalide(s), {fmt(r['repaired'])} réparée(s).")
        if crs:
            out.append(f"Mesures effectuées dans le CRS projeté {crs}.")
    elif t == "terrain":
        s = r.get("statistics", {})
        out.append(f"Altitude : min {fmt(s.get('min'), 'm', 1)}, moyenne {fmt(s.get('mean'), 'm', 1)}, "
                   f"max {fmt(s.get('max'), 'm', 1)}.")
        if "slope_statistics" in r:
            ss = r["slope_statistics"]
            out.append(f"Pente : moyenne {fmt(ss.get('mean'), '°', 1)}, P90 {fmt(ss.get('p90'), '°', 1)}, "
                       f"max {fmt(ss.get('max'), '°', 1)}.")
        for c in r.get("classes", []):
            out.append(f"Classe {c['label']} : {fmt(c['area_km2'], 'km²', 3)} ({c['share']:.0%}).")
    elif t == "ndvi":
        s = r.get("statistics", {})
        out.append(f"NDVI moyen {fmt(s.get('mean'), '', 3)} (min {fmt(s.get('min'), '', 2)}, "
                   f"max {fmt(s.get('max'), '', 2)}) sur {fmt(s.get('valid_pixels'))} pixels valides.")
        for c in r.get("classes", []):
            out.append(f"{c['label']} : {fmt(c['area_km2'], 'km²', 3)} ({c['share']:.0%}).")
    elif t == "change-detection":
        out.append(f"Méthode : {r.get('method')}.")
        for c in r.get("classes", []):
            out.append(f"{c['label']} : {fmt(c['area_km2'], 'km²', 3)} ({c['share']:.0%}).")
    elif t == "flood-susceptibility":
        for c in r.get("class_areas", []):
            out.append(f"Susceptibilité {c['label'].lower()} : {fmt(c['area_km2'], 'km²', 3)} ({c['share']:.0%}).")
        drivers = r.get("high_class_drivers") or []
        if drivers:
            top = ", ".join(f"{d['label']} (contribution {fmt(d['weighted_contribution'], '', 2)})" for d in drivers[:3])
            out.append(f"Facteurs dominants en classe élevée : {top}.")
        out.append(f"Facteurs utilisés : {', '.join(r.get('factors_used', []))} ; confiance {r.get('confidence')}.")
    return out


def recommendations(run: AnalysisRun) -> list[str]:
    """Pistes d'action prudentes (Planning Agent) — jamais une décision à la place d'un expert."""
    r = run.result or {}
    t = run.analysis_type
    recs: list[str] = []
    if run.status != "succeeded":
        return ["Corriger les données ou paramètres signalés puis relancer l'analyse."]
    if t == "flood-susceptibility":
        high = next((c for c in r.get("class_areas", []) if c["class"] == 3), None)
        if high and high["share"] > 0.2:
            recs.append("Prioriser une vérification terrain des secteurs classés « élevée » "
                        f"({high['share']:.0%} de la zone).")
        if "distance_to_water" not in r.get("factors_used", []):
            recs.append("Ajouter une couche des cours d'eau / oueds pour compléter l'analyse.")
        recs.append("Confronter la carte aux inondations historiques connues (ex. épisodes documentés localement).")
        recs.append("Faire valider la méthode et les pondérations par un hydrologue avant toute utilisation.")
    elif t == "ndvi":
        if (r.get("statistics", {}).get("nodata_ratio") or 0) > 0.2:
            recs.append("Choisir une scène moins nuageuse ou appliquer un masque de qualité (SCL).")
        recs.append("Comparer avec une seconde date de même saison pour suivre l'évolution.")
    elif t == "change-detection":
        recs.append("Examiner visuellement les secteurs de changement potentiel sur des images haute résolution.")
        recs.append("Vérifier que les deux dates sont de même saison pour limiter les effets phénologiques.")
    elif t == "terrain":
        recs.append("Utiliser les classes de pente comme facteur d'entrée d'analyses de risque ou d'aménagement.")
    elif t == "vector":
        if r.get("operation") in {"within_distance", "count"}:
            recs.append("Croiser ce résultat avec des données de population ou d'occupation du sol.")
    recs.append("Documenter la source et la date des données avant diffusion.")
    return recs
