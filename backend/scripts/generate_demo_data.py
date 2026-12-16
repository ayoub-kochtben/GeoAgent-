"""Génère le jeu de démonstration SYNTHÉTIQUE autour de Sfax (déterministe, graine fixe).

    python -m scripts.generate_demo_data      (depuis backend/)

Les données ne décrivent PAS le terrain réel : elles servent à démontrer les traitements.
Sortie : data/samples/*.geojson, *.tif et catalog.json (source, licence, emprise, CRS, résolution, limites).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.transform import from_origin
from shapely.geometry import LineString, Polygon, box

OUT = Path(__file__).resolve().parents[2] / "data" / "samples"
SEED = 20261216
CRS_UTM = "EPSG:32632"
CREATED = date(2026, 12, 16).isoformat()
LICENSE = "CC0 1.0 — données synthétiques générées par GeoAgent AI"

# Emprise UTM 32N (m) couvrant ≈ 10,68–10,82 °E × 34,69–34,80 °N
X0, Y0 = 653_000.0, 3_852_000.0   # coin haut-gauche
WIDTH_M, HEIGHT_M = 13_000.0, 12_000.0


def to_wgs(geoms: list, crs: str = CRS_UTM) -> gpd.GeoSeries:
    return gpd.GeoSeries(geoms, crs=crs).to_crs("EPSG:4326")


def wadi_line() -> LineString:
    # Oued synthétique : du nord-ouest vers la côte au sud-est, légèrement sinueux
    t = np.linspace(0, 1, 60)
    x = X0 + 1500 + t * 10_000 + 400 * np.sin(t * 7)
    y = Y0 - 1500 - t * 9_000 + 300 * np.cos(t * 5)
    return LineString(np.column_stack([x, y]))


def dem(res: float = 30.0) -> tuple[np.ndarray, object]:
    rng = np.random.default_rng(SEED)
    cols, rows = int(WIDTH_M / res), int(HEIGHT_M / res)
    xs = X0 + (np.arange(cols) + 0.5) * res
    ys = Y0 - (np.arange(rows) + 0.5) * res
    xx, yy = np.meshgrid(xs, ys)
    # Pente régionale : altitude croissante vers l'intérieur (nord-ouest), ~0 m sur la « côte » sud-est
    u = ((xx - X0) / WIDTH_M + (Y0 - yy) / HEIGHT_M) / 2
    base = 85 * (1 - u) ** 1.4
    # Vallée de l'oued : dépression gaussienne autour de la ligne
    line = wadi_line()
    from shapely import distance, points

    d = distance(points(xx.ravel(), yy.ravel()), line).reshape(xx.shape)
    valley = -9 * np.exp(-(d / 450) ** 2)
    hills = 6 * np.sin(xx / 1300) * np.cos(yy / 1700)
    noise = rng.normal(0, 0.6, xx.shape)
    elev = np.clip(base + valley + hills + noise, 0.5, None).astype("float32")
    # Une frange de NoData pour tester la gestion des valeurs absentes
    elev[:3, :] = -9999
    return elev, from_origin(X0, Y0, res, res)


def satellite(date_index: int, res: float = 20.0) -> tuple[np.ndarray, object]:
    rng = np.random.default_rng(SEED + date_index)
    cols, rows = int(WIDTH_M / res), int(HEIGHT_M / res)
    xs = X0 + (np.arange(cols) + 0.5) * res
    ys = Y0 - (np.arange(rows) + 0.5) * res
    xx, yy = np.meshgrid(xs, ys)
    cx, cy = X0 + 9_500, Y0 - 8_000  # « ville » synthétique : faible végétation
    urban = np.exp(-(((xx - cx) / 2600) ** 2 + ((yy - cy) / 2300) ** 2))
    groves = 0.5 + 0.5 * np.sin(xx / 400) * np.sin(yy / 350)  # oliveraies en damier
    veg = np.clip(0.65 * (1 - urban) * (0.6 + 0.4 * groves), 0, 1)
    if date_index == 1:
        # Période B : un secteur de végétation en baisse, un autre en hausse (changements synthétiques)
        veg = veg - 0.35 * np.exp(-(((xx - (X0 + 4_000)) / 900) ** 2 + ((yy - (Y0 - 4_000)) / 700) ** 2))
        veg = veg + 0.25 * np.exp(-(((xx - (X0 + 7_000)) / 800) ** 2 + ((yy - (Y0 - 10_000)) / 600) ** 2))
        veg = np.clip(veg, 0, 1)
    ndvi = -0.05 + 0.8 * veg + rng.normal(0, 0.02, xx.shape)
    red = np.clip(0.12 - 0.08 * veg + rng.normal(0, 0.004, xx.shape), 0.01, 0.6)
    nir = np.clip(red * (1 + ndvi) / (1 - ndvi), 0.01, 0.8)
    data = np.stack([red, nir]) / 0.0001
    return data.astype("uint16"), from_origin(X0, Y0, res, res)


def write_tif(path: Path, data: np.ndarray, transform: object, nodata: float | int, desc: list[str],
              tags: dict[str, str]) -> None:
    arr = data if data.ndim == 3 else data[np.newaxis]
    with rasterio.open(path, "w", driver="GTiff", height=arr.shape[1], width=arr.shape[2], count=arr.shape[0],
                       dtype=arr.dtype, crs=CRS_UTM, transform=transform, nodata=nodata, compress="deflate") as dst:
        dst.write(arr)
        for i, d in enumerate(desc, 1):
            dst.set_band_description(i, d)
        dst.update_tags(**tags)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    catalog: list[dict] = []

    zone_utm = box(X0 + 2_000, Y0 - 10_500, X0 + 11_500, Y0 - 1_500)
    zone = to_wgs([zone_utm])
    gpd.GeoDataFrame({"name": ["Zone d'étude démo — Sfax (synthétique)"]}, geometry=zone).to_file(
        OUT / "sfax_study_area.geojson", driver="GeoJSON")

    cx, cy = X0 + 9_500, Y0 - 8_000
    roads = [LineString([(cx, cy), (cx + np.cos(a) * 7_000, cy + np.sin(a) * 7_000)])
             for a in np.radians([100, 135, 170, 205, 60, 20])]
    roads.append(LineString([(X0 + 1_000, Y0 - 6_000), (X0 + 12_500, Y0 - 6_500)]))
    road_gdf = gpd.GeoDataFrame({"name": [f"Route synthétique R{i + 1}" for i in range(len(roads))],
                                 "type": ["primaire"] * 4 + ["secondaire"] * 3},
                                geometry=to_wgs(roads)).clip(to_wgs([box(X0, Y0 - HEIGHT_M, X0 + WIDTH_M, Y0)]))
    road_gdf.to_file(OUT / "sfax_roads_synthetic.geojson", driver="GeoJSON")

    buildings = []
    for _ in range(450):
        r = abs(rng.normal(0, 2_300))
        a = rng.uniform(0, 2 * np.pi)
        x, y = cx + r * np.cos(a), cy + r * np.sin(a)
        w, h = rng.uniform(10, 30), rng.uniform(10, 25)
        buildings.append(Polygon([(x, y), (x + w, y), (x + w, y + h), (x, y + h)]))
    bld = gpd.GeoDataFrame({"id": range(1, len(buildings) + 1), "usage": rng.choice(["résidentiel", "commerce",
                                                                                      "industrie"], len(buildings))},
                           geometry=to_wgs(buildings))
    bld.to_file(OUT / "sfax_buildings_synthetic.geojson", driver="GeoJSON")

    gpd.GeoDataFrame({"name": ["Oued synthétique"]}, geometry=to_wgs([wadi_line()])).to_file(
        OUT / "sfax_wadi_synthetic.geojson", driver="GeoJSON")

    elev, tr = dem()
    write_tif(OUT / "sfax_dem_synthetic.tif", elev, tr, -9999, ["elevation (m)"],
              {"synthetic": "true", "description": "MNT synthétique de démonstration"})
    for i, d in enumerate(["2024-03-15", "2025-03-15"]):
        data, tr2 = satellite(i)
        write_tif(OUT / f"sfax_s2like_{d}.tif", data, tr2, 0, ["red (B04-like)", "nir (B08-like)"],
                  {"synthetic": "true", "date": d, "scale": "0.0001"})

    common = {"source": "Synthétique — généré par backend/scripts/generate_demo_data.py", "license": LICENSE,
              "created": CREATED, "limits": "Ne décrit pas le terrain réel de Sfax ; démonstration uniquement.",
              "synthetic": True}
    bounds = [round(v, 5) for v in to_wgs([box(X0, Y0 - HEIGHT_M, X0 + WIDTH_M, Y0)]).total_bounds]
    catalog = [
        {"file": "sfax_study_area.geojson", "name": "Zone d'étude démo (Sfax)", "role": "boundary", "crs": "EPSG:4326",
         "extent": [round(v, 5) for v in zone.total_bounds], **common},
        {"file": "sfax_roads_synthetic.geojson", "name": "Routes (synthétiques)", "role": "roads", "crs": "EPSG:4326",
         "extent": bounds, **common},
        {"file": "sfax_buildings_synthetic.geojson", "name": "Bâtiments (synthétiques)", "role": "buildings",
         "crs": "EPSG:4326", "extent": bounds, **common},
        {"file": "sfax_wadi_synthetic.geojson", "name": "Oued (synthétique)", "role": "water", "crs": "EPSG:4326",
         "extent": bounds, **common},
        {"file": "sfax_dem_synthetic.tif", "name": "MNT (synthétique, 30 m)", "role": "dem", "crs": CRS_UTM,
         "resolution_m": 30, "extent": bounds, **common},
        {"file": "sfax_s2like_2024-03-15.tif", "name": "Image type Sentinel-2 2024-03-15 (synthétique)",
         "role": "satellite", "crs": CRS_UTM, "resolution_m": 20, "date": "2024-03-15", "bands": {"red": 1, "nir": 2},
         "scale": 0.0001, "extent": bounds, **common},
        {"file": "sfax_s2like_2025-03-15.tif", "name": "Image type Sentinel-2 2025-03-15 (synthétique)",
         "role": "satellite", "crs": CRS_UTM, "resolution_m": 20, "date": "2025-03-15", "bands": {"red": 1, "nir": 2},
         "scale": 0.0001, "extent": bounds, **common},
    ]
    (OUT / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Jeu de démonstration écrit dans {OUT}")


if __name__ == "__main__":
    main()
