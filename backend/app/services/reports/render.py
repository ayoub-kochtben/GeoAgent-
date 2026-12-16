"""Rendu d'images : aperçus raster RGBA pour Leaflet (EPSG:3857) et cartes du rapport PDF."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from rasterio.crs import CRS  # noqa: E402
from rasterio.transform import array_bounds  # noqa: E402
from rasterio.warp import Resampling, transform_bounds  # noqa: E402

from app.models import DataLayer  # noqa: E402
from app.services import layers as layer_svc  # noqa: E402
from app.services.raster import core as rc  # noqa: E402

CLASS_COLORS = {
    "flood": {1: "#4caf50", 2: "#ffb300", 3: "#d32f2f"},
    "change": {1: "#c62828", 2: "#cfd8dc", 3: "#2e7d32"},
    "classes": {1: "#fff5d6", 2: "#fdd49e", 3: "#fc8d59", 4: "#d7301f", 5: "#7f0000", 6: "#3b0000"},
}
CONTINUOUS = {
    "ndvi": ("RdYlGn", -0.2, 0.9),
    "slope": ("YlOrBr", 0, 30),
    "dem": ("terrain", None, None),
    "score": ("YlOrRd", 0, 1),
    "diverging": ("RdBu", -0.5, 0.5),
}


def palette_for(layer: DataLayer) -> str:
    meta = layer.source_metadata or {}
    if meta.get("palette"):
        return str(meta["palette"])
    if layer.role == "dem":
        return "dem"
    if layer.role == "satellite":
        return "satellite"
    return "dem"


def _class_cmap(palette: str, labels: dict[Any, str]) -> tuple[ListedColormap, BoundaryNorm, list[dict[str, str]]]:
    colors = CLASS_COLORS.get(palette, CLASS_COLORS["classes"])
    keys = sorted(int(k) for k in labels)
    cols = [colors.get(k, "#999999") for k in keys]
    cmap = ListedColormap(cols)
    norm = BoundaryNorm([k - 0.5 for k in keys] + [keys[-1] + 0.5], cmap.N)
    legend = [{"color": c, "label": str(labels.get(k, labels.get(str(k), k)))} for k, c in zip(keys, cols, strict=True)]
    return cmap, norm, legend


def colorize(layer: DataLayer, values: np.ndarray) -> tuple[np.ndarray, list[dict[str, str]]]:
    """Renvoie une image RGBA (uint8) et la légende associée."""
    palette = palette_for(layer)
    meta = layer.source_metadata or {}
    if palette in CLASS_COLORS or meta.get("class_labels"):
        labels = meta.get("class_labels") or {}
        cmap, norm, legend = _class_cmap(palette, labels)
        rgba = cmap(norm(np.nan_to_num(values, nan=0)))
        rgba[(~np.isfinite(values)) | (values == 0), 3] = 0
        rgba[np.isfinite(values) & (values > 0), 3] = 0.75
        if palette == "change":  # « stable » discret pour laisser voir le fond de carte
            rgba[values == 2, 3] = 0.12
        return (rgba * 255).astype("uint8"), legend
    if palette == "satellite" and values.ndim == 3:
        band = values[min(1, values.shape[0] - 1)]
        palette_name, lo, hi = "gray", None, None
        values = band
    else:
        palette_name, lo, hi = CONTINUOUS.get(palette, ("viridis", None, None))
        if values.ndim == 3:
            values = values[0]
    finite = values[np.isfinite(values)]
    if lo is None or hi is None:
        lo, hi = (float(np.percentile(finite, 2)), float(np.percentile(finite, 98))) if finite.size else (0, 1)
    span = (hi - lo) or 1.0
    cmap = plt.get_cmap(palette_name)
    rgba = cmap(np.clip((values - lo) / span, 0, 1))
    rgba[~np.isfinite(values), 3] = 0
    rgba[np.isfinite(values), 3] = 0.8
    legend = [{"color": matplotlib.colors.to_hex(cmap(x)), "label": f"{lo + x * span:.2f}"} for x in (0.0, 0.25, 0.5, 0.75, 1.0)]
    return (rgba * 255).astype("uint8"), legend


def raster_preview(layer: DataLayer, max_size: int = 1024) -> tuple[bytes, list[list[float]], list[dict[str, str]]]:
    """PNG reprojeté en Web Mercator + bornes lat/lon pour L.imageOverlay."""
    path = layer_svc.raster_path(layer)
    palette = palette_for(layer)
    bands = None if palette == "satellite" else [1]
    grid = rc.read_grid(path, None, bands)
    rows, cols = grid.shape
    scale = max(rows, cols) / max_size
    res = None
    if scale > 1:
        from rasterio.warp import calculate_default_transform

        b = array_bounds(rows, cols, grid.transform)
        t, _, _ = calculate_default_transform(grid.crs, "EPSG:3857", cols, rows, *b)
        res = abs(t.a) * scale
    meta = layer.source_metadata or {}
    resampling = Resampling.nearest if meta.get("class_labels") else Resampling.bilinear
    merc = rc.reproject_grid(grid, CRS.from_epsg(3857), res, resampling=resampling)
    values = merc.data if palette == "satellite" else merc.band(0)
    rgba, legend = colorize(layer, values)
    buf = io.BytesIO()
    plt.imsave(buf, rgba, format="png")
    r2, c2 = merc.shape
    west, south, east, north = transform_bounds("EPSG:3857", "EPSG:4326", *array_bounds(r2, c2, merc.transform))
    return buf.getvalue(), [[south, west], [north, east]], legend


def map_figure(zone: Any, raster_layer: DataLayer | None, vector_layers: list[DataLayer], title: str,
               out_path: Path) -> list[dict[str, str]]:
    """Carte statique (EPSG:4326) pour le rapport : zone d'étude, raster de résultat, vecteurs."""
    import geopandas as gpd

    fig, ax = plt.subplots(figsize=(7.2, 5.6), dpi=150)
    legend: list[dict[str, str]] = []
    handles = []
    if raster_layer is not None:
        grid = rc.read_grid(layer_svc.raster_path(raster_layer), None, [1])
        geo = rc.reproject_grid(grid, CRS.from_epsg(4326),
                                resampling=Resampling.nearest if (raster_layer.source_metadata or {}).get("class_labels")
                                else Resampling.bilinear)
        rgba, legend = colorize(raster_layer, geo.band(0))
        r, c = geo.shape
        w, s, e, n = array_bounds(r, c, geo.transform)
        ax.imshow(rgba, extent=(w, e, s, n), zorder=1)
        handles += [Patch(facecolor=item["color"], label=item["label"]) for item in legend]
    colors = ["#1565c0", "#6d4c41", "#00838f", "#7b1fa2"]
    for i, vl in enumerate(vector_layers[:4]):
        gdf = layer_svc.load_vector(vl)
        if gdf.empty:
            continue
        gdf.plot(ax=ax, color=colors[i % 4], linewidth=0.8, markersize=4, alpha=0.7, zorder=2 + i)
        handles.append(Patch(facecolor=colors[i % 4], label=vl.name[:40]))
    if zone is not None:
        gpd.GeoSeries([zone], crs="EPSG:4326").boundary.plot(ax=ax, color="#0d47a1", linewidth=1.6, zorder=10)
        handles.append(Patch(facecolor="none", edgecolor="#0d47a1", label="Zone d'étude"))
        minx, miny, maxx, maxy = zone.bounds
        dx, dy = (maxx - minx) * 0.05, (maxy - miny) * 0.05
        ax.set_xlim(minx - dx, maxx + dx)
        ax.set_ylim(miny - dy, maxy + dy)
    ax.set_title(title, fontsize=10)
    ax.set_xlabel("Longitude (°)", fontsize=8)
    ax.set_ylabel("Latitude (°)", fontsize=8)
    ax.tick_params(labelsize=7)
    ax.grid(True, linewidth=0.3, alpha=0.5)
    ax.annotate("N ↑", xy=(0.96, 0.94), xycoords="axes fraction", ha="center", fontsize=9, fontweight="bold")
    if handles:
        ax.legend(handles=handles, loc="lower left", fontsize=6.5, framealpha=0.85)
    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, format="png")
    plt.close(fig)
    return legend
