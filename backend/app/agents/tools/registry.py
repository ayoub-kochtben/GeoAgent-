"""Outils typés appelables par les agents.

Chaque outil a un schéma d'entrée Pydantic, un agent responsable, des préconditions
déclaratives (zone, couches par rôle) et délègue le calcul aux services déterministes
(via `runner.run_and_wait`, donc tracé, borné en temps et annulable). Aucun outil
n'exécute de commande système ni n'accède à un autre projet.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.models import AnalysisRun, DataLayer, Project, Report, User
from app.services.analysis import runner, summaries
from app.services.geospatial.vector import GeoToolError

# Arguments « couche » : identifiant de couche OU rôle (buildings, roads, water, dem, satellite…)
LayerRef = str


class NoArgs(BaseModel):
    pass


class CountArgs(BaseModel):
    layer: LayerRef = "buildings"


class WithinArgs(BaseModel):
    target: LayerRef = "buildings"
    reference: LayerRef = "roads"
    distance_m: float = Field(gt=0, le=50_000)


class BufferArgs(BaseModel):
    layer: LayerRef = "roads"
    distance_m: float = Field(gt=0, le=50_000)


class DemArgs(BaseModel):
    dem: LayerRef = "dem"


class NdviArgs(BaseModel):
    layer: LayerRef = "satellite"


class ChangeArgs(BaseModel):
    layer_a: LayerRef = "satellite#older"
    layer_b: LayerRef = "satellite#newer"
    threshold: float = Field(default=0.1, gt=0, le=2)


class FloodArgs(BaseModel):
    dem: LayerRef = "dem"
    water: LayerRef | None = "water?"
    weights: dict[str, float] | None = None


class SceneArgs(BaseModel):
    start: date | None = None
    end: date | None = None
    max_cloud: float = Field(default=30, ge=0, le=100)


class ReportArgs(BaseModel):
    run_id: str | None = Field(default=None, description="Run à documenter ; par défaut le dernier run réussi")


@dataclass
class ToolContext:
    db: Session
    project: Project
    user: User
    question: str
    produced_runs: list[str] = field(default_factory=list)


@dataclass
class Tool:
    name: str
    agent: str
    description: str
    args_model: type[BaseModel]
    handler: Callable[[ToolContext, Any], dict[str, Any]]
    needs_zone: bool = False
    layer_args: tuple[str, ...] = ()


def _run(ctx: ToolContext, analysis_type: str, params: dict[str, Any]) -> dict[str, Any]:
    run = runner.run_and_wait(ctx.db, ctx.project, ctx.user, analysis_type, params)
    ctx.produced_runs.append(run.id)
    return _outcome_from_run(run)


def _outcome_from_run(run: AnalysisRun) -> dict[str, Any]:
    ok = run.status == "succeeded"
    return {
        "status": "succeeded" if ok else "failed",
        "run_id": run.id,
        "facts": summaries.facts(run) if ok else [],
        "data": {k: v for k, v in (run.result or {}).items() if k not in {"sources"}},
        "output_layer_ids": run.output_layer_ids or [],
        "sources": (run.result or {}).get("sources", []),
        "warnings": run.warnings or [],
        "error": run.error_message,
    }


def t_zone_area(ctx: ToolContext, a: NoArgs) -> dict[str, Any]:
    return _run(ctx, "vector", {"operation": "area"})


def t_list_layers(ctx: ToolContext, a: NoArgs) -> dict[str, Any]:
    layers = ctx.db.query(DataLayer).filter(DataLayer.project_id == ctx.project.id).all()
    facts = [f"{l.name} ({l.layer_type}, rôle {l.role}"
             + (f", {l.feature_count} entités" if l.feature_count is not None else "") + ")" for l in layers]
    return {"status": "succeeded", "facts": facts or ["Aucune couche dans ce projet."],
            "data": {"count": len(layers)}, "output_layer_ids": [], "sources": [], "warnings": []}


def t_count(ctx: ToolContext, a: CountArgs) -> dict[str, Any]:
    return _run(ctx, "vector", {"operation": "count", "layer_id": a.layer})


def t_within(ctx: ToolContext, a: WithinArgs) -> dict[str, Any]:
    return _run(ctx, "vector", {"operation": "within_distance", "layer_id": a.target,
                                "other_layer_id": a.reference, "distance_m": a.distance_m})


def t_buffer(ctx: ToolContext, a: BufferArgs) -> dict[str, Any]:
    return _run(ctx, "vector", {"operation": "buffer", "layer_id": a.layer, "distance_m": a.distance_m})


def t_slope(ctx: ToolContext, a: DemArgs) -> dict[str, Any]:
    return _run(ctx, "terrain", {"dem_layer_id": a.dem, "operation": "classify"})


def t_ndvi(ctx: ToolContext, a: NdviArgs) -> dict[str, Any]:
    return _run(ctx, "ndvi", {"layer_id": a.layer})


def t_change(ctx: ToolContext, a: ChangeArgs) -> dict[str, Any]:
    return _run(ctx, "change-detection", {"layer_a_id": a.layer_a, "layer_b_id": a.layer_b,
                                          "mode": "ndvi", "threshold": a.threshold})


def t_flood(ctx: ToolContext, a: FloodArgs) -> dict[str, Any]:
    params: dict[str, Any] = {"dem_layer_id": a.dem, "water_layer_id": a.water}
    if a.weights:
        params["weights"] = {k: v for k, v in a.weights.items() if k in {"elevation", "slope", "distance_to_water"}}
    return _run(ctx, "flood-susceptibility", params)


def t_explain_flood(ctx: ToolContext, a: NoArgs) -> dict[str, Any]:
    run = (ctx.db.query(AnalysisRun)
           .filter(AnalysisRun.project_id == ctx.project.id, AnalysisRun.analysis_type == "flood-susceptibility",
                   AnalysisRun.status == "succeeded")
           .order_by(AnalysisRun.created_at.desc()).first())
    if run is None:
        return {"status": "failed", "error": "Aucune analyse de susceptibilité n'a encore été calculée.",
                "facts": [], "data": {}, "output_layer_ids": [], "sources": [], "warnings": []}
    r = run.result
    facts = [f"Méthode : {r.get('method')} (v{run.algorithm_version})."]
    facts += [f"Pondération effective « {k} » : {v:.2f} ({r.get('weights_status')})."
              for k, v in r.get("weights_effective", {}).items()]
    for row in r.get("factor_means_by_class", []):
        parts = [f"{k} moyen {v}" for k, v in row.items() if k != "class" and v is not None]
        facts.append(f"Classe {row['class']} : " + ", ".join(parts) + ".")
    for d in r.get("high_class_drivers", []):
        facts.append(f"En classe élevée, {d['label']} : valeur normalisée moyenne {d['mean_normalized_in_high']}, "
                     f"contribution pondérée {d['weighted_contribution']}.")
    out = _outcome_from_run(run)
    out["facts"] = facts
    return out


def t_scenes(ctx: ToolContext, a: SceneArgs) -> dict[str, Any]:
    from app.services.satellite import stac

    zone = ctx.project.study_area_geometry
    end = a.end or date.today()
    start = a.start or end - timedelta(days=90)
    try:
        scenes = stac.search_scenes(zone, start, end, a.max_cloud, limit=5)
    except GeoToolError as exc:
        return {"status": "failed", "error": str(exc), "facts": [], "data": {}, "output_layer_ids": [],
                "sources": [], "warnings": ["Source satellite indisponible : utilisez les données d'exemple."]}
    facts = [f"Scène {s['id']} du {str(s['datetime'])[:10]}, nuages {s['cloud_cover']} %, résolution 10 m."
             for s in scenes] or [f"Aucune scène trouvée entre {start} et {end} sous {a.max_cloud:g} % de nuages."]
    return {"status": "succeeded", "facts": facts,
            "data": {"scenes": [{k: v for k, v in s.items() if k != "_item"} for s in scenes],
                     "period": [start.isoformat(), end.isoformat()]},
            "output_layer_ids": [], "sources": [{"name": "Catalogue STAC Sentinel-2 L2A", "type": "catalogue",
                                                 "origin": "Earth Search / Copernicus", "date": end.isoformat()}],
            "warnings": []}


def t_report(ctx: ToolContext, a: ReportArgs) -> dict[str, Any]:
    from app.services.reports.service import create_report

    run = None
    run_id = a.run_id or (ctx.produced_runs[-1] if ctx.produced_runs else None)
    if run_id:
        run = ctx.db.get(AnalysisRun, run_id)
        if run is None or run.project_id != ctx.project.id:
            run = None
    if run is None:
        run = (ctx.db.query(AnalysisRun)
               .filter(AnalysisRun.project_id == ctx.project.id, AnalysisRun.status == "succeeded")
               .order_by(AnalysisRun.created_at.desc()).first())
    if run is None:
        return {"status": "failed", "error": "Aucune analyse réussie à documenter.", "facts": [], "data": {},
                "output_layer_ids": [], "sources": [], "warnings": []}
    report: Report = create_report(ctx.db, ctx.project, run, ctx.question)
    if report.status != "succeeded":
        return {"status": "failed", "error": report.error_message, "facts": [], "data": {}, "output_layer_ids": [],
                "sources": [], "warnings": []}
    return {"status": "succeeded", "report_id": report.id, "run_id": run.id,
            "facts": [f"Rapport PDF généré pour « {summaries.run_title(run)} »."],
            "data": {"report_id": report.id}, "output_layer_ids": [], "sources": [], "warnings": []}


TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("list_layers", "geospatial_data", "Lister les couches disponibles du projet", NoArgs, t_list_layers),
    Tool("zone_area", "map_analysis", "Surface et périmètre de la zone d'étude", NoArgs, t_zone_area, needs_zone=True),
    Tool("count_in_zone", "map_analysis", "Compter les entités d'une couche dans la zone et densité/km²", CountArgs,
         t_count, needs_zone=True, layer_args=("layer",)),
    Tool("features_within_distance", "map_analysis",
         "Entités d'une couche cible à moins de N mètres d'une couche de référence", WithinArgs, t_within,
         layer_args=("target", "reference")),
    Tool("buffer", "map_analysis", "Zone tampon de N mètres autour d'une couche", BufferArgs, t_buffer,
         layer_args=("layer",)),
    Tool("terrain_slope", "map_analysis", "Pente et classes de pente à partir du MNT", DemArgs, t_slope,
         layer_args=("dem",)),
    Tool("search_satellite_scenes", "satellite_analysis", "Rechercher des scènes Sentinel-2 sur la zone",
         SceneArgs, t_scenes, needs_zone=True),
    Tool("ndvi", "satellite_analysis", "Calcul du NDVI sur une couche satellite (rouge + PIR)", NdviArgs, t_ndvi,
         layer_args=("layer",)),
    Tool("change_detection", "satellite_analysis", "Comparer deux périodes (différence de NDVI)", ChangeArgs,
         t_change, layer_args=("layer_a", "layer_b")),
    Tool("flood_susceptibility", "risk_assessment", "Susceptibilité indicative aux inondations (MNT requis)",
         FloodArgs, t_flood, needs_zone=True, layer_args=("dem", "water")),
    Tool("explain_flood", "risk_assessment", "Expliquer les facteurs de la dernière carte de susceptibilité",
         NoArgs, t_explain_flood),
    Tool("generate_report", "report", "Générer le rapport PDF de la dernière analyse", ReportArgs, t_report),
]}


def catalog_for_prompt() -> str:
    lines = []
    for t in TOOLS.values():
        fields = {k: (str(v.annotation).replace("typing.", ""), v.default)
                  for k, v in t.args_model.model_fields.items()}
        lines.append(f"- {t.name} [{t.agent}] : {t.description}. Arguments : "
                     + (", ".join(f"{k} (défaut {d!r})" for k, (_, d) in fields.items()) or "aucun"))
    return "\n".join(lines)
