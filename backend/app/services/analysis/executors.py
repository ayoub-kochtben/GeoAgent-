"""Exécuteurs déterministes des analyses. Chaque exécuteur :
- reçoit des paramètres validés (schemas.analysis) ;
- vérifie que les couches appartiennent au projet ;
- enregistre sa progression ; produit des couches de résultat et un résumé chiffré.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import geopandas as gpd
import numpy as np
from shapely.geometry import box
from sqlalchemy.orm import Session

from app.models import DataLayer, Project
from app.schemas.analysis import (
    ChangeParams,
    FloodParams,
    NdviParams,
    TerrainParams,
    VectorParams,
)
from app.services import layers as layer_svc
from app.services.geospatial import flood, vector
from app.services.geospatial.vector import GeoToolError
from app.services.raster import core as rc
from app.services.satellite import indices

ALGO_VERSIONS = {
    "vector": vector.VECTOR_ALGO_VERSION,
    "terrain": "1.0.0",
    "ndvi": indices.NDVI_ALGO_VERSION,
    "change-detection": indices.CHANGE_ALGO_VERSION,
    "flood-susceptibility": flood.FLOOD_ALGO_VERSION,
}


@dataclass
class ExecContext:
    db: Session
    project: Project
    progress: Callable[[str, float], None]
    warnings: list[str] = field(default_factory=list)
    input_layer_ids: list[str] = field(default_factory=list)
    output_layer_ids: list[str] = field(default_factory=list)
    sources: list[dict[str, Any]] = field(default_factory=list)

    def layer(self, layer_id: str | None, expected: str | None = None) -> DataLayer:
        if not layer_id:
            raise GeoToolError("Couche non précisée.")
        layer = self.db.get(DataLayer, layer_id)
        if layer is None or layer.project_id != self.project.id:
            raise GeoToolError("Couche introuvable dans ce projet.")
        if expected and layer.layer_type != expected:
            raise GeoToolError(f"La couche « {layer.name} » doit être de type {expected}.")
        if layer.id not in self.input_layer_ids:
            self.input_layer_ids.append(layer.id)
            meta = layer.source_metadata or {}
            self.sources.append({
                "layer_id": layer.id, "name": layer.name, "type": layer.layer_type, "role": layer.role,
                "source_type": layer.source_type, "crs": layer.crs,
                "origin": meta.get("origin") or meta.get("provider") or layer.source_type,
                "date": meta.get("datetime") or meta.get("date") or layer.created_at.date().isoformat(),
                "synthetic": bool(meta.get("synthetic")),
            })
        return layer

    @property
    def zone(self):  # noqa: ANN201
        return self.project.study_area_geometry

    def require_zone(self):  # noqa: ANN201
        if self.zone is None:
            raise GeoToolError("Aucune zone d'étude : dessinez ou importez une zone sur la carte.")
        return self.zone

    def save_vector(self, gdf: gpd.GeoDataFrame, name: str, meta: dict[str, Any]) -> DataLayer:
        layer = layer_svc.save_vector_layer(self.db, self.project, gdf, name, "generated", "result", meta)
        self.output_layer_ids.append(layer.id)
        return layer

    def save_raster(self, grid_arr: np.ndarray, grid: rc.Grid, name: str, meta: dict[str, Any],
                    dtype: str = "float32", nodata: float | int = np.nan,
                    descriptions: list[str] | None = None) -> DataLayer:
        tmp = Path(tempfile.mkdtemp(prefix="geoagent-out-")) / "out.tif"
        rc.write_grid(tmp, grid_arr, grid.transform, grid.crs, dtype=dtype, nodata=nodata,
                      descriptions=descriptions)
        layer = layer_svc.save_raster_layer(self.db, self.project, tmp, name, "generated", "result", meta)
        tmp.parent.rmdir()
        self.output_layer_ids.append(layer.id)
        return layer


# ---------------------------------------------------------------------------- vecteur
def run_vector(ctx: ExecContext, p: VectorParams) -> dict[str, Any]:
    ctx.progress("Chargement des couches", 0.1)
    op = p.operation
    if op == "area":
        if p.layer_id:
            gdf = layer_svc.load_vector(ctx.layer(p.layer_id, "vector"))
            geom = gdf.union_all()
        else:
            geom = ctx.require_zone()
        ctx.progress("Calcul de surface et périmètre", 0.6)
        return {"operation": op, **vector.area_perimeter(geom)}

    main = layer_svc.load_vector(ctx.layer(p.layer_id, "vector"))
    other = layer_svc.load_vector(ctx.layer(p.other_layer_id, "vector")) if p.other_layer_id else None
    ctx.progress("Traitement géométrique", 0.5)
    name = ctx.db.get(DataLayer, p.layer_id).name  # type: ignore[union-attr]

    if op == "distance":
        assert other is not None
        return {"operation": op, **vector.distance_between(main.union_all(), other.union_all())}
    if op == "buffer":
        out = vector.buffer_layer(main, p.distance_m or 0)
        area = vector.area_perimeter(out.union_all())
        layer = ctx.save_vector(out, f"Buffer {p.distance_m:g} m — {name}", {"operation": op})
        return {"operation": op, "distance_m": p.distance_m, "buffer_area_km2": area["area_km2"],
                "metric_crs": area["metric_crs"], "output_layer": layer.id}
    if op in {"intersection", "union", "difference"}:
        assert other is not None
        out = vector.overlay(main, other, op)  # type: ignore[arg-type]
        layer = ctx.save_vector(out, f"{op.capitalize()} — {name}", {"operation": op})
        res: dict[str, Any] = {"operation": op, "feature_count": int(len(out)), "output_layer": layer.id}
        if not out.empty and any(t in ("Polygon", "MultiPolygon") for t in out.geom_type):
            polys = out[out.geom_type.isin(["Polygon", "MultiPolygon"])]
            res.update({"area_km2": vector.area_perimeter(polys.union_all())["area_km2"]})
        return res
    if op == "count":
        zone = ctx.require_zone()
        return {"operation": op, "layer": name, **vector.count_in_zone(main, zone)}
    if op == "clip":
        zone = ctx.require_zone()
        out = vector.clip_to_zone(main, zone)
        layer = ctx.save_vector(out, f"Découpage — {name}", {"operation": op})
        return {"operation": op, "feature_count": int(len(out)), "input_count": int(len(main)),
                "output_layer": layer.id}
    if op == "within_distance":
        assert other is not None
        selected, stats = vector.features_within_distance(main, other, p.distance_m or 0)
        layer = ctx.save_vector(selected, f"{name} à moins de {p.distance_m:g} m", {"operation": op})
        return {"operation": op, "target_layer": name, **stats, "output_layer": layer.id}
    if op == "validate":
        repaired, report = vector.validate_geometries(main, repair=p.repair)
        res = {"operation": op, **report, "feature_count": int(len(main))}
        if p.repair and report["repaired"]:
            res["output_layer"] = ctx.save_vector(repaired, f"Réparé — {name}", {"operation": op}).id
        return res
    raise GeoToolError("Opération inconnue.")


# ---------------------------------------------------------------------------- terrain
def run_terrain(ctx: ExecContext, p: TerrainParams) -> dict[str, Any]:
    layer = ctx.layer(p.dem_layer_id, "raster")
    zone = ctx.zone if p.clip_to_zone else None
    if p.clip_to_zone and zone is None:
        ctx.warnings.append("Pas de zone d'étude : traitement sur toute l'emprise du raster.")
    ctx.progress("Lecture et découpage du raster", 0.2)
    grid = rc.read_grid(layer_svc.raster_path(layer), zone, [p.band])
    native_res = list(grid.pixel_size)
    ctx.progress("Reprojection en CRS métrique", 0.4)
    grid = rc.to_metric(grid, zone)
    result: dict[str, Any] = {"operation": p.operation, "native_resolution": native_res,
                              "resolution_m": list(grid.pixel_size), "metric_crs": grid.crs.to_string(),
                              "statistics": rc.describe(grid.band(0))}
    if p.operation == "stats":
        return result
    ctx.progress("Calcul de la pente", 0.6)
    slope = rc.slope_degrees(grid)
    result["slope_statistics"] = rc.describe(slope)
    if p.operation == "slope":
        out = ctx.save_raster(slope, grid, f"Pente (°) — {layer.name}", {"unit": "degree", "palette": "slope"})
        result["output_layer"] = out.id
        return result
    ctx.progress("Classification par seuils", 0.8)
    classes = rc.classify(slope, p.thresholds)
    labels = {i + 1: lab for i, lab in enumerate(_threshold_labels(p.thresholds, "°"))}
    result["thresholds"] = p.thresholds
    result["classes"] = rc.class_areas(classes, grid.pixel_area_m2, labels)
    out = ctx.save_raster(classes, grid, f"Classes de pente — {layer.name}",
                          {"palette": "classes", "class_labels": labels}, dtype="uint8", nodata=0)
    result["output_layer"] = out.id
    return result


def _threshold_labels(th: list[float], unit: str) -> list[str]:
    labels = [f"< {th[0]:g}{unit}"]
    labels += [f"{a:g}–{b:g}{unit}" for a, b in zip(th, th[1:], strict=False)]
    labels.append(f"> {th[-1]:g}{unit}")
    return labels


# ---------------------------------------------------------------------------- NDVI
def _red_nir(layer: DataLayer, red: int | None, nir: int | None) -> tuple[int, int, float, float]:
    meta = layer.source_metadata or {}
    bands = meta.get("bands") or {}
    red = red or bands.get("red")
    nir = nir or bands.get("nir")
    if not red or not nir:
        raise GeoToolError(f"Bandes rouge/PIR non identifiées pour « {layer.name} » : précisez red_band et nir_band.")
    if meta.get("band_count", 0) and max(red, nir) > meta["band_count"]:
        raise GeoToolError(f"« {layer.name} » ne contient que {meta['band_count']} bande(s).")
    return red, nir, float(meta.get("scale", 1.0)), float(meta.get("offset", 0.0))


def _ndvi_grid(ctx: ExecContext, layer: DataLayer, red: int | None, nir: int | None,
               zone: Any, like: rc.Grid | None = None) -> rc.Grid:
    r, n, scale, offset = _red_nir(layer, red, nir)
    grid = rc.read_grid(layer_svc.raster_path(layer), zone, [r, n])
    values = indices.ndvi(grid.band(0), grid.band(1), scale, offset)
    g = rc.Grid(values[np.newaxis, ...], grid.transform, grid.crs)
    if like is not None:
        return indices.align(g, like)
    return rc.to_metric(g, zone)


def run_ndvi(ctx: ExecContext, p: NdviParams) -> dict[str, Any]:
    layer = ctx.layer(p.layer_id, "raster")
    zone = ctx.zone if p.clip_to_zone else None
    ctx.progress("Lecture des bandes rouge et PIR", 0.3)
    grid = _ndvi_grid(ctx, layer, p.red_band, p.nir_band, zone)
    ctx.progress("Statistiques NDVI", 0.7)
    summary = indices.ndvi_summary(grid.band(0), grid.pixel_area_m2)
    if summary["statistics"]["valid_pixels"] == 0:
        raise GeoToolError("Aucun pixel valide : bandes vides, NoData ou zone hors image.")
    if summary["statistics"]["nodata_ratio"] > 0.3:
        ctx.warnings.append(f"{summary['statistics']['nodata_ratio']:.0%} de pixels NoData (nuages, masque, bords).")
    if not (layer.source_metadata or {}).get("cloud_mask_applied"):
        ctx.warnings.append("Aucun masque de nuages appliqué : des nuages peuvent abaisser le NDVI.")
    out = ctx.save_raster(grid.band(0), grid, f"NDVI — {layer.name}", {"palette": "ndvi", "unit": "NDVI"})
    return {"formula": "NDVI = (NIR - Red) / (NIR + Red)", "resolution_m": list(grid.pixel_size),
            "metric_crs": grid.crs.to_string(), **summary, "output_layer": out.id}


# ---------------------------------------------------------------------------- changements
def run_change(ctx: ExecContext, p: ChangeParams) -> dict[str, Any]:
    la, lb = ctx.layer(p.layer_a_id, "raster"), ctx.layer(p.layer_b_id, "raster")
    zone = ctx.zone if p.clip_to_zone else None
    ctx.progress("Préparation période A", 0.2)
    if p.mode == "ndvi":
        a = _ndvi_grid(ctx, la, None, None, zone)
        ctx.progress("Préparation et alignement période B", 0.45)
        b = _ndvi_grid(ctx, lb, None, None, zone, like=a)
    else:
        a = rc.to_metric(rc.read_grid(layer_svc.raster_path(la), zone, [p.band]), zone)
        ctx.progress("Préparation et alignement période B", 0.45)
        b = rc.read_grid(layer_svc.raster_path(lb), zone, [p.band])
    ra, rb = (la.source_metadata or {}).get("resolution"), (lb.source_metadata or {}).get("resolution")
    if ra and rb and abs(ra[0] - rb[0]) > 1e-9:
        ctx.warnings.append(f"Résolutions différentes ({ra[0]:g} vs {rb[0]:g}) : B ré-échantillonné sur A.")
    ctx.progress("Différence et classification", 0.7)
    diff, classes, stats = indices.change_detection(a, b, p.threshold)
    if stats["overlap_ratio"] < 0.5:
        ctx.warnings.append("Recouvrement faible entre les deux périodes.")
    d_layer = ctx.save_raster(diff, a, f"Différence {p.mode.upper()} B−A", {"palette": "diverging"})
    c_layer = ctx.save_raster(classes, a, "Changements potentiels",
                              {"palette": "change", "class_labels": indices.CHANGE_LABELS}, dtype="uint8", nodata=0)
    date_a = (la.source_metadata or {}).get("datetime") or (la.source_metadata or {}).get("date")
    date_b = (lb.source_metadata or {}).get("datetime") or (lb.source_metadata or {}).get("date")
    return {"mode": p.mode, "period_a": {"layer": la.name, "date": date_a},
            "period_b": {"layer": lb.name, "date": date_b},
            "method": f"Différence {p.mode.upper()} (B − A) puis seuil symétrique ±{p.threshold:g}",
            "interpretation_note": "Changements potentiels : ne permettent pas à eux seuls de conclure à une "
                                   "construction, une déforestation ou une cause précise.",
            "resolution_m": list(a.pixel_size), "metric_crs": a.crs.to_string(), **stats,
            "output_layers": {"difference": d_layer.id, "classes": c_layer.id}}


# ---------------------------------------------------------------------------- inondation
def run_flood(ctx: ExecContext, p: FloodParams) -> dict[str, Any]:
    zone = ctx.require_zone()
    dem_layer = ctx.layer(p.dem_layer_id, "raster")
    ctx.progress("Vérification et préparation du MNT", 0.15)
    grid = rc.to_metric(rc.read_grid(layer_svc.raster_path(dem_layer), zone, [1]), zone)
    water = None
    if p.water_layer_id:
        wl = ctx.layer(p.water_layer_id, "vector")
        ctx.progress("Chargement des cours d'eau", 0.3)
        water = layer_svc.load_vector(wl)
        rows, cols = grid.shape
        from rasterio.transform import array_bounds

        ext = box(*array_bounds(rows, cols, grid.transform))
        reach = gpd.GeoSeries([ext], crs=grid.crs).to_crs("EPSG:4326").iloc[0].buffer(0.05)
        water = water[water.intersects(reach)]
        if water.empty:
            ctx.warnings.append("Aucun cours d'eau à proximité de la zone : facteur distance ignoré.")
            water = None
    ctx.progress("Normalisation et pondération des facteurs", 0.55)
    out = flood.compute(grid, water, p.weights, p.thresholds)
    ctx.warnings.extend(out["summary"]["warnings"])
    ctx.progress("Écriture des couches de résultat", 0.8)
    labels = flood.CLASS_LABELS
    c_layer = ctx.save_raster(out["classes"], grid, "Susceptibilité indicative aux inondations",
                              {"palette": "flood", "class_labels": labels, "disclaimer": flood.DISCLAIMER},
                              dtype="uint8", nodata=0)
    s_layer = ctx.save_raster(out["score"], grid, "Score de susceptibilité (0–1)", {"palette": "score"})
    return {**out["summary"], "output_layers": {"classes": c_layer.id, "score": s_layer.id}}


EXECUTORS: dict[str, Callable[[ExecContext, Any], dict[str, Any]]] = {
    "vector": run_vector,
    "terrain": run_terrain,
    "ndvi": run_ndvi,
    "change-detection": run_change,
    "flood-susceptibility": run_flood,
}
