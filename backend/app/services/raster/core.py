"""Primitives raster (Rasterio / NumPy) : lecture, découpage, reprojection, statistiques, écriture.

Convention interne : tableaux float64 avec NaN pour NoData, accompagnés de leur
transform affine et de leur CRS. Les mesures de surface utilisent un CRS métrique.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
import rasterio.windows
from rasterio.crs import CRS
from rasterio.features import geometry_mask
from rasterio.transform import Affine, array_bounds
from rasterio.warp import (
    Resampling,
    calculate_default_transform,
    reproject,
    transform_geom,
)
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry

from app.core.config import get_settings
from app.services.geospatial.crs import metric_crs_for
from app.services.geospatial.vector import GeoToolError


@dataclass
class Grid:
    data: np.ndarray  # (bands, rows, cols) float64, NaN = NoData
    transform: Affine
    crs: CRS

    @property
    def shape(self) -> tuple[int, int]:
        return self.data.shape[1], self.data.shape[2]

    @property
    def pixel_size(self) -> tuple[float, float]:
        return abs(self.transform.a), abs(self.transform.e)

    @property
    def pixel_area_m2(self) -> float:
        if self.crs.is_geographic:
            raise GeoToolError("Surface de pixel demandée sur un raster non projeté.")
        w, h = self.pixel_size
        return w * h

    def band(self, i: int = 0) -> np.ndarray:
        return self.data[i]


def read_grid(path: Path, zone: BaseGeometry | None = None, bands: list[int] | None = None) -> Grid:
    """Lit les bandes demandées (1-indexées), découpées à l'emprise de la zone si fournie."""
    settings = get_settings()
    with rasterio.open(path) as src:
        if src.crs is None:
            raise GeoToolError("Raster sans système de coordonnées.")
        idx = bands or list(range(1, src.count + 1))
        if any(b < 1 or b > src.count for b in idx):
            raise GeoToolError(f"Bande inexistante (le raster a {src.count} bande(s)).")
        window = None
        if zone is not None:
            zone_native = transform_geom("EPSG:4326", src.crs, mapping(zone))
            from rasterio.features import bounds as geom_bounds
            from rasterio.windows import from_bounds

            zb = geom_bounds(zone_native)
            sb = src.bounds
            if zb[2] <= sb.left or zb[0] >= sb.right or zb[3] <= sb.bottom or zb[1] >= sb.top:
                raise GeoToolError("La zone d'étude ne recouvre pas ce raster.")
            window = from_bounds(*zb, transform=src.transform).round_offsets().round_lengths()
            window = window.intersection(rasterio.windows.Window(0, 0, src.width, src.height))
        h = int(window.height) if window else src.height
        w = int(window.width) if window else src.width
        if h * w * len(idx) > settings.max_raster_pixels:
            raise GeoToolError("Zone trop grande pour la résolution du raster (limite de pixels).")
        arr = src.read(idx, window=window, masked=True).astype("float64")
        transform = src.window_transform(window) if window else src.transform
        data = arr.filled(np.nan)
        crs = src.crs
    if zone is not None:
        zone_native = transform_geom("EPSG:4326", crs, mapping(zone))
        outside = geometry_mask([zone_native], out_shape=data.shape[1:], transform=transform, invert=False)
        data[:, outside] = np.nan
    return Grid(data=data, transform=transform, crs=crs)


def to_metric(grid: Grid, zone: BaseGeometry | None = None, resolution: float | None = None,
              dst_crs: str | None = None) -> Grid:
    """Reprojette vers un CRS métrique (UTM local) si nécessaire."""
    if not grid.crs.is_geographic and dst_crs is None and resolution is None:
        return grid
    if dst_crs is None:
        if zone is None:
            rows, cols = grid.shape
            west, south, east, north = array_bounds(rows, cols, grid.transform)
            from shapely.geometry import box

            zone = box(west, south, east, north) if grid.crs.is_geographic else None
        dst_crs = metric_crs_for(zone) if zone is not None else grid.crs.to_string()
    return reproject_grid(grid, CRS.from_user_input(dst_crs), resolution)


def reproject_grid(grid: Grid, dst_crs: CRS, resolution: float | None = None,
                   like: Grid | None = None, resampling: Resampling = Resampling.bilinear) -> Grid:
    bands, rows, cols = grid.data.shape
    if like is not None:
        dst_transform, dst_rows, dst_cols, dst_crs = like.transform, like.shape[0], like.shape[1], like.crs
    else:
        bounds = array_bounds(rows, cols, grid.transform)
        kwargs: dict[str, Any] = {"resolution": resolution} if resolution else {}
        dst_transform, dst_cols, dst_rows = calculate_default_transform(
            grid.crs, dst_crs, cols, rows, bounds[0], bounds[1], bounds[2], bounds[3], **kwargs
        )
    out = np.full((bands, dst_rows, dst_cols), np.nan, dtype="float64")
    for b in range(bands):
        reproject(source=grid.data[b], destination=out[b], src_transform=grid.transform, src_crs=grid.crs,
                  dst_transform=dst_transform, dst_crs=dst_crs, src_nodata=np.nan, dst_nodata=np.nan,
                  resampling=resampling)
    return Grid(data=out, transform=dst_transform, crs=dst_crs)


def describe(values: np.ndarray) -> dict[str, Any]:
    valid = values[np.isfinite(values)]
    total = int(values.size)
    if valid.size == 0:
        return {"valid_pixels": 0, "total_pixels": total, "nodata_ratio": 1.0}
    return {
        "valid_pixels": int(valid.size),
        "total_pixels": total,
        "nodata_ratio": round(1 - valid.size / total, 4) if total else 0.0,
        "min": round(float(valid.min()), 4),
        "max": round(float(valid.max()), 4),
        "mean": round(float(valid.mean()), 4),
        "std": round(float(valid.std()), 4),
        "median": round(float(np.median(valid)), 4),
        "p10": round(float(np.percentile(valid, 10)), 4),
        "p90": round(float(np.percentile(valid, 90)), 4),
    }


def slope_degrees(grid: Grid) -> np.ndarray:
    """Pente (degrés) par différences finies centrées (méthode de Horn simplifiée via np.gradient)."""
    if grid.crs.is_geographic:
        raise GeoToolError("La pente doit être calculée sur un MNT projeté en mètres.")
    dem = grid.band(0)
    px, py = grid.pixel_size
    filled = np.where(np.isfinite(dem), dem, np.nanmean(dem) if np.isfinite(dem).any() else 0.0)
    dz_dy, dz_dx = np.gradient(filled, py, px)
    slope = np.degrees(np.arctan(np.hypot(dz_dx, dz_dy)))
    slope[~np.isfinite(dem)] = np.nan
    return slope


def classify(values: np.ndarray, thresholds: list[float]) -> np.ndarray:
    """Classes 1..n+1 selon des seuils croissants ; 0 = NoData."""
    if sorted(thresholds) != list(thresholds) or len(set(thresholds)) != len(thresholds):
        raise GeoToolError("Les seuils doivent être strictement croissants.")
    out = np.digitize(np.nan_to_num(values, nan=-np.inf), thresholds) + 1
    out = out.astype("uint8")
    out[~np.isfinite(values)] = 0
    return out


def class_areas(classes: np.ndarray, pixel_area_m2: float, labels: dict[int, str]) -> list[dict[str, Any]]:
    valid = int((classes > 0).sum())
    rows = []
    for value, label in labels.items():
        n = int((classes == value).sum())
        rows.append({
            "class": value, "label": label, "pixels": n,
            "area_m2": round(n * pixel_area_m2, 1), "area_km2": round(n * pixel_area_m2 / 1e6, 4),
            "share": round(n / valid, 4) if valid else 0.0,
        })
    return rows


def write_grid(path: Path, arrays: np.ndarray, transform: Affine, crs: CRS, dtype: str = "float32",
               nodata: float | int = np.nan, descriptions: list[str] | None = None,
               tags: dict[str, str] | None = None) -> Path:
    data = arrays if arrays.ndim == 3 else arrays[np.newaxis, ...]
    if dtype.startswith("uint") or dtype.startswith("int"):
        out = np.nan_to_num(data, nan=nodata).astype(dtype)
    else:
        out = data.astype(dtype)
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", driver="GTiff", height=out.shape[1], width=out.shape[2], count=out.shape[0],
                       dtype=dtype, crs=crs, transform=transform, nodata=nodata, compress="deflate") as dst:
        dst.write(out)
        if descriptions:
            for i, d in enumerate(descriptions, start=1):
                dst.set_band_description(i, d)
        if tags:
            dst.update_tags(**tags)
    return path
