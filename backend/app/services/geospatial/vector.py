"""Analyses vectorielles déterministes (GeoPandas / Shapely).

Toutes les entrées/sorties sont en EPSG:4326 ; les mesures sont faites dans le CRS
UTM local renvoyé par `metric_crs_for` et ce CRS est indiqué dans chaque résultat.
"""

from __future__ import annotations

from typing import Any, Literal

import geopandas as gpd
import pandas as pd
from shapely import make_valid
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry

from app.services.geospatial.crs import WGS84, metric_crs_for

VECTOR_ALGO_VERSION = "1.0.0"


class GeoToolError(ValueError):
    """Erreur explicite d'un outil géospatial (message destiné à l'utilisateur)."""


def _ensure_4326(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    if gdf.crs is None:
        raise GeoToolError("La couche n'a pas de système de coordonnées.")
    return gdf if gdf.crs.to_string() == WGS84 else gdf.to_crs(WGS84)


def _zone_series(zone: BaseGeometry) -> gpd.GeoSeries:
    if zone is None or zone.is_empty:
        raise GeoToolError("Aucune zone d'étude n'est définie.")
    return gpd.GeoSeries([zone], crs=WGS84)


def area_perimeter(zone: BaseGeometry) -> dict[str, Any]:
    if zone.geom_type not in {"Polygon", "MultiPolygon"}:
        raise GeoToolError("La surface ne peut être calculée que pour un polygone.")
    crs = metric_crs_for(zone)
    projected = _zone_series(zone).to_crs(crs).iloc[0]
    return {
        "area_m2": round(projected.area, 2),
        "area_km2": round(projected.area / 1e6, 4),
        "area_ha": round(projected.area / 1e4, 2),
        "perimeter_m": round(projected.length, 2),
        "metric_crs": crs,
    }


def distance_between(a: BaseGeometry, b: BaseGeometry) -> dict[str, Any]:
    crs = metric_crs_for(a.union(b))
    s = gpd.GeoSeries([a, b], crs=WGS84).to_crs(crs)
    return {"distance_m": round(float(s.iloc[0].distance(s.iloc[1])), 2), "metric_crs": crs}


def buffer_layer(gdf: gpd.GeoDataFrame, distance_m: float, dissolve: bool = True) -> gpd.GeoDataFrame:
    if not 0 < distance_m <= 50_000:
        raise GeoToolError("La distance de buffer doit être comprise entre 0 et 50 000 m.")
    gdf = _ensure_4326(gdf)
    if gdf.empty:
        raise GeoToolError("La couche est vide.")
    crs = metric_crs_for(gdf.union_all())
    buffered = gdf.to_crs(crs).buffer(distance_m)
    if dissolve:
        out = gpd.GeoDataFrame({"buffer_m": [distance_m]}, geometry=[buffered.union_all()], crs=crs)
    else:
        out = gpd.GeoDataFrame(gdf.drop(columns="geometry").assign(buffer_m=distance_m), geometry=buffered, crs=crs)
    return out.to_crs(WGS84)


def overlay(a: gpd.GeoDataFrame, b: gpd.GeoDataFrame,
            how: Literal["intersection", "union", "difference"]) -> gpd.GeoDataFrame:
    if how not in {"intersection", "union", "difference"}:
        raise GeoToolError("Opération non supportée.")
    a, b = _ensure_4326(a), _ensure_4326(b)
    result = gpd.overlay(a, b, how=how, keep_geom_type=False)
    return result[~result.geometry.is_empty]


def clip_to_zone(gdf: gpd.GeoDataFrame, zone: BaseGeometry) -> gpd.GeoDataFrame:
    gdf = _ensure_4326(gdf)
    return gpd.clip(gdf, _zone_series(zone))


def count_in_zone(gdf: gpd.GeoDataFrame, zone: BaseGeometry) -> dict[str, Any]:
    """Compte les entités dont le représentant (point intérieur) tombe dans la zone, puis la densité/km²."""
    gdf = _ensure_4326(gdf)
    reps = gdf.geometry.representative_point()
    count = int(reps.within(zone).sum())
    area = area_perimeter(zone)
    density = count / area["area_km2"] if area["area_km2"] > 0 else None
    return {
        "count": count,
        "total_features": int(len(gdf)),
        "zone_area_km2": area["area_km2"],
        "density_per_km2": round(density, 3) if density is not None else None,
        "metric_crs": area["metric_crs"],
    }


def features_within_distance(target: gpd.GeoDataFrame, reference: gpd.GeoDataFrame,
                             distance_m: float) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    """Entités de `target` situées à moins de `distance_m` d'une entité de `reference`."""
    if not 0 < distance_m <= 50_000:
        raise GeoToolError("La distance doit être comprise entre 0 et 50 000 m.")
    target, reference = _ensure_4326(target), _ensure_4326(reference)
    if target.empty or reference.empty:
        raise GeoToolError("Une des couches est vide.")
    crs = metric_crs_for(pd.concat([target.geometry, reference.geometry]).union_all())
    t, r = target.to_crs(crs), reference.to_crs(crs)
    zone = r.buffer(distance_m).union_all()
    mask = t.intersects(zone)
    selected = target[mask.values].copy()
    selected["distance_m"] = t[mask.values].geometry.distance(r.union_all()).round(1).values
    return selected, {
        "selected_count": int(mask.sum()),
        "total_count": int(len(target)),
        "distance_m": distance_m,
        "metric_crs": crs,
    }


def validate_geometries(gdf: gpd.GeoDataFrame, repair: bool = False) -> tuple[gpd.GeoDataFrame, dict[str, Any]]:
    invalid = ~gdf.geometry.is_valid
    empty = gdf.geometry.is_empty | gdf.geometry.isna()
    report = {"invalid_count": int(invalid.sum()), "empty_count": int(empty.sum()), "repaired": 0}
    if repair and report["invalid_count"]:
        gdf = gdf.copy()
        gdf.loc[invalid, "geometry"] = gdf.loc[invalid, "geometry"].apply(make_valid)
        report["repaired"] = report["invalid_count"]
    if report["empty_count"]:
        gdf = gdf[~empty]
    return gdf, report


def layer_length_km(gdf: gpd.GeoDataFrame) -> float:
    gdf = _ensure_4326(gdf)
    crs = metric_crs_for(gdf.union_all())
    return round(float(gdf.to_crs(crs).length.sum()) / 1000, 3)


def to_feature_collection(gdf: gpd.GeoDataFrame, limit: int | None = None) -> dict[str, Any]:
    gdf = _ensure_4326(gdf)
    if limit is not None:
        gdf = gdf.head(limit)
    features = []
    props = gdf.drop(columns="geometry")
    for geom, (_, row) in zip(gdf.geometry, props.iterrows(), strict=True):
        clean = {k: (None if pd.isna(v) else (v.isoformat() if hasattr(v, "isoformat") else v))
                 for k, v in row.items()}
        features.append({"type": "Feature", "geometry": mapping(geom) if geom is not None else None,
                         "properties": clean})
    return {"type": "FeatureCollection", "features": features}
