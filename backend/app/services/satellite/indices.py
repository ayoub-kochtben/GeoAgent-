"""Indices spectraux et détection de changements potentiels.

NDVI = (NIR - Red) / (NIR + Red). Les pixels NoData, NaN ou à dénominateur nul
restent NoData ; les valeurs hors [-1, 1] (artefacts) sont écartées. Une différence
d'indice n'est jamais qualifiée de « déforestation » ou de « construction » :
on parle de « changement potentiel » avec la méthode et les seuils utilisés.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from app.services.raster.core import Grid, class_areas, describe, reproject_grid
from app.services.vector_guard import ensure_metric

NDVI_ALGO_VERSION = "1.0.0"
CHANGE_ALGO_VERSION = "1.0.0"

NDVI_CLASSES = {1: "Sol nu / eau / bâti (< 0,2)", 2: "Végétation clairsemée (0,2–0,5)", 3: "Végétation dense (> 0,5)"}
CHANGE_LABELS = {1: "Diminution potentielle", 2: "Stable", 3: "Augmentation potentielle"}


def ndvi(red: np.ndarray, nir: np.ndarray, scale: float = 1.0, offset: float = 0.0,
         invalid_mask: np.ndarray | None = None) -> np.ndarray:
    red = red.astype("float64") * scale + offset
    nir = nir.astype("float64") * scale + offset
    denom = nir + red
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (nir - red) / denom
    bad = ~np.isfinite(out) | (denom == 0) | (out < -1) | (out > 1)
    if invalid_mask is not None:
        bad |= invalid_mask
    out[bad] = np.nan
    return out


def ndvi_summary(values: np.ndarray, pixel_area_m2: float) -> dict[str, Any]:
    from app.services.raster.core import classify

    classes = classify(values, [0.2, 0.5])
    return {"statistics": describe(values), "classes": class_areas(classes, pixel_area_m2, NDVI_CLASSES)}


def align(b: Grid, a: Grid) -> Grid:
    """Ré-échantillonne B sur la grille de A (même CRS, transform et taille)."""
    if b.crs == a.crs and b.transform == a.transform and b.shape == a.shape:
        return b
    return reproject_grid(b, a.crs, like=a)


def change_detection(a: Grid, b: Grid, threshold: float) -> tuple[np.ndarray, np.ndarray, dict[str, Any]]:
    """Différence B - A sur la grille de A puis classification par seuil symétrique."""
    if threshold <= 0:
        raise ValueError("Le seuil doit être positif.")
    ensure_metric(a.crs)
    b_aligned = align(b, a)
    diff = b_aligned.band(0) - a.band(0)
    classes = np.zeros(diff.shape, dtype="uint8")
    finite = np.isfinite(diff)
    classes[finite & (diff <= -threshold)] = 1
    classes[finite & (np.abs(diff) < threshold)] = 2
    classes[finite & (diff >= threshold)] = 3
    resampled = not (b.crs == a.crs and b.transform == a.transform and b.shape == a.shape)
    stats = {
        "difference": describe(diff),
        "classes": class_areas(classes, a.pixel_area_m2, CHANGE_LABELS),
        "threshold": threshold,
        "resampled_b_to_a": resampled,
        "overlap_ratio": round(float(finite.sum()) / max(int(np.isfinite(a.band(0)).sum()), 1), 4),
    }
    return diff, classes, stats
