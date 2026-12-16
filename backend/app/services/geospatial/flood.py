"""Susceptibilité indicative aux inondations — analyse multicritère pondérée.

Méthode (documentée dans docs/methods/flood-susceptibility.md) :
1. MNT obligatoire, découpé à la zone puis projeté en UTM local (résolution conservée).
2. Facteurs : altitude (bas = plus susceptible), pente (faible = plus susceptible),
   distance aux cours d'eau (proche = plus susceptible, si couche « water » fournie).
3. Normalisation min-max dans la zone, inversée pour les trois facteurs → [0, 1].
4. Somme pondérée ; pondérations = HYPOTHÈSES DE DÉMONSTRATION, modifiables,
   renormalisées sur les facteurs disponibles.
5. Classes par seuils configurables : faible / modérée / élevée.

Ce n'est ni une prévision ni une alerte : résultat indicatif à valider localement.
"""

from __future__ import annotations

from typing import Any

import geopandas as gpd
import numpy as np
from rasterio.features import rasterize
from scipy.ndimage import distance_transform_edt

from app.services.geospatial.vector import GeoToolError
from app.services.raster.core import Grid, class_areas, describe, slope_degrees

FLOOD_ALGO_VERSION = "1.0.0"
DISCLAIMER = (
    "Estimation indicative de susceptibilité — ne constitue pas une prévision ni une alerte officielle. "
    "Validation par des données locales et des spécialistes nécessaire."
)
DEFAULT_WEIGHTS = {"elevation": 0.35, "slope": 0.30, "distance_to_water": 0.35}
DEFAULT_THRESHOLDS = [0.4, 0.65]
CLASS_LABELS = {1: "Faible", 2: "Modérée", 3: "Élevée"}
FACTOR_LABELS = {
    "elevation": "Altitude (basse = plus susceptible)",
    "slope": "Pente (faible = plus susceptible)",
    "distance_to_water": "Distance aux cours d'eau (proche = plus susceptible)",
}
MAX_WATER_DISTANCE_M = 2000.0


def normalize_inverse(values: np.ndarray, cap: float | None = None) -> np.ndarray:
    """Min-max inversé : la valeur la plus basse vaut 1, la plus haute 0. NaN conservés."""
    v = values.copy()
    if cap is not None:
        v = np.minimum(v, cap)
    finite = np.isfinite(v)
    if not finite.any():
        return np.full_like(v, np.nan)
    lo, hi = float(np.nanmin(v)), float(np.nanmax(v))
    if hi - lo < 1e-9:
        out = np.full_like(v, 0.5)
    else:
        out = 1.0 - (v - lo) / (hi - lo)
    out[~finite] = np.nan
    return out


def water_distance(grid: Grid, water: gpd.GeoDataFrame) -> np.ndarray:
    """Distance euclidienne (m) de chaque pixel au cours d'eau le plus proche."""
    w = water.to_crs(grid.crs)
    shapes = [(geom, 1) for geom in w.geometry if geom is not None and not geom.is_empty]
    if not shapes:
        raise GeoToolError("La couche de cours d'eau est vide.")
    mask = rasterize(shapes, out_shape=grid.shape, transform=grid.transform, fill=0, all_touched=True,
                     dtype="uint8")
    if mask.sum() == 0:
        raise GeoToolError("Aucun cours d'eau ne traverse l'emprise du MNT.")
    px, py = grid.pixel_size
    return distance_transform_edt(mask == 0, sampling=(py, px)).astype("float64")


def compute(dem: Grid, water: gpd.GeoDataFrame | None, weights: dict[str, float] | None = None,
            thresholds: list[float] | None = None) -> dict[str, Any]:
    if dem.crs.is_geographic:
        raise GeoToolError("Le MNT doit être projeté en mètres avant l'analyse.")
    elevation = dem.band(0)
    valid = np.isfinite(elevation)
    if valid.sum() < 25:
        raise GeoToolError("Trop peu de pixels valides du MNT dans la zone d'étude.")
    weights = {**DEFAULT_WEIGHTS, **(weights or {})}
    thresholds = thresholds or DEFAULT_THRESHOLDS
    if len(thresholds) != 2 or not 0 < thresholds[0] < thresholds[1] < 1:
        raise GeoToolError("Deux seuils croissants entre 0 et 1 sont attendus.")
    if any(w < 0 for w in weights.values()):
        raise GeoToolError("Les pondérations doivent être positives.")

    warnings: list[str] = []
    factors: dict[str, np.ndarray] = {
        "elevation": normalize_inverse(elevation),
        "slope": normalize_inverse(slope_degrees(dem), cap=30.0),
    }
    raw: dict[str, np.ndarray] = {"elevation": elevation, "slope": slope_degrees(dem)}
    if water is not None and not water.empty:
        dist = water_distance(dem, water)
        dist[~valid] = np.nan
        raw["distance_to_water"] = dist
        factors["distance_to_water"] = normalize_inverse(dist, cap=MAX_WATER_DISTANCE_M)
    else:
        warnings.append("Aucune couche de cours d'eau : facteur « distance aux cours d'eau » non pris en compte, "
                        "confiance réduite.")

    used = {k: weights[k] for k in factors if weights.get(k, 0) > 0}
    total = sum(used.values())
    if total <= 0:
        raise GeoToolError("Aucun facteur pondéré disponible.")
    effective = {k: round(v / total, 4) for k, v in used.items()}
    score = np.zeros_like(elevation)
    for k, w in effective.items():
        score += w * np.nan_to_num(factors[k], nan=0.0)
    score[~valid] = np.nan

    classes = np.zeros(score.shape, dtype="uint8")
    classes[valid & (score < thresholds[0])] = 1
    classes[valid & (score >= thresholds[0]) & (score < thresholds[1])] = 2
    classes[valid & (score >= thresholds[1])] = 3

    contributions = []
    for value, label in CLASS_LABELS.items():
        sel = classes == value
        row: dict[str, Any] = {"class": label}
        for k in effective:
            row[k] = round(float(np.nanmean(raw[k][sel])), 2) if sel.any() else None
        contributions.append(row)
    high = classes == 3
    drivers = []
    if high.any():
        for k, w in effective.items():
            drivers.append({"factor": k, "label": FACTOR_LABELS[k], "weight": w,
                            "mean_normalized_in_high": round(float(np.nanmean(factors[k][high])), 3),
                            "weighted_contribution": round(w * float(np.nanmean(factors[k][high])), 3)})
        drivers.sort(key=lambda d: d["weighted_contribution"], reverse=True)

    confidence = "modérée" if "distance_to_water" in effective else "faible"
    return {
        "score": score,
        "classes": classes,
        "summary": {
            "method": "Analyse multicritère pondérée (somme linéaire de facteurs normalisés min-max)",
            "algorithm_version": FLOOD_ALGO_VERSION,
            "factors_used": list(effective),
            "weights_requested": {k: weights[k] for k in DEFAULT_WEIGHTS},
            "weights_effective": effective,
            "weights_status": "Hypothèses de démonstration, modifiables — non calibrées sur des événements observés",
            "thresholds": thresholds,
            "class_areas": class_areas(classes, dem.pixel_area_m2, CLASS_LABELS),
            "factor_means_by_class": contributions,
            "high_class_drivers": drivers,
            "score_statistics": describe(score),
            "elevation_statistics": describe(elevation),
            "slope_statistics": describe(raw["slope"]),
            "resolution_m": list(dem.pixel_size),
            "metric_crs": dem.crs.to_string(),
            "confidence": confidence,
            "disclaimer": DISCLAIMER,
            "limitations": [
                "Pas de modélisation hydrologique (accumulation de flux, débits, précipitations).",
                "Pondérations non calibrées : hypothèses de démonstration.",
                "Normalisation relative à la zone : les classes ne sont pas comparables entre zones.",
                "Qualité dépendante de la résolution et de la date du MNT.",
            ],
            "warnings": warnings,
        },
    }
