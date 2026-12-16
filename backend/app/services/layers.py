"""Persistance et chargement des couches (fichiers + métadonnées en base)."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import geopandas as gpd
import rasterio
import rasterio.crs
from shapely.geometry import box
from sqlalchemy.orm import Session

from app.models import DataLayer, Project
from app.services import storage
from app.services.geospatial.importer import ImportResult, guess_role
from app.services.geospatial.vector import GeoToolError

ROLES = {"buildings", "roads", "water", "dem", "satellite", "landcover", "boundary", "result", "other"}


def save_vector_layer(db: Session, project: Project, gdf: gpd.GeoDataFrame, name: str, source_type: str,
                      role: str | None = None, metadata: dict[str, Any] | None = None) -> DataLayer:
    gdf = gdf.to_crs("EPSG:4326") if gdf.crs and gdf.crs.to_string() != "EPSG:4326" else gdf
    key = storage.new_key("outputs" if source_type == "generated" else "uploads", project.id, "geojson")
    path = storage.prepare(key)
    if gdf.empty:
        path.write_text('{"type":"FeatureCollection","features":[]}', encoding="utf-8")
        bounds = None
    else:
        gdf.to_file(path, driver="GeoJSON", engine="pyogrio")
        bounds = box(*gdf.total_bounds)
    types = sorted(set(gdf.geom_type.dropna())) if not gdf.empty else []
    layer = DataLayer(
        project_id=project.id, name=name[:160], layer_type="vector", source_type=source_type,
        role=role if role in ROLES else guess_role(name, types, "vector", {}),
        storage_key=key, source_metadata={"geometry_types": types, **(metadata or {})},
        crs="EPSG:4326", bounds=bounds, feature_count=int(len(gdf)),
    )
    db.add(layer)
    db.flush()
    return layer


def save_raster_layer(db: Session, project: Project, src_path: Path, name: str, source_type: str,
                      role: str | None = None, metadata: dict[str, Any] | None = None,
                      force_crs: str | None = None, move: bool = True) -> DataLayer:
    key = storage.new_key("outputs" if source_type == "generated" else "uploads", project.id, "tif")
    path = storage.prepare(key)
    if move:
        shutil.move(str(src_path), path)
    else:
        shutil.copyfile(src_path, path)
    if force_crs:
        with rasterio.open(path, "r+") as dst:
            dst.crs = rasterio.crs.CRS.from_user_input(force_crs)
    with rasterio.open(path) as src:
        from rasterio.warp import transform_bounds

        bounds = transform_bounds(src.crs, "EPSG:4326", *src.bounds, densify_pts=21)
        crs = src.crs.to_string()
        info = {"band_count": src.count, "width": src.width, "height": src.height,
                "resolution": [abs(src.res[0]), abs(src.res[1])], "nodata": src.nodata, "dtype": src.dtypes[0]}
    meta = {**info, **(metadata or {})}
    layer = DataLayer(
        project_id=project.id, name=name[:160], layer_type="raster", source_type=source_type,
        role=role if role in ROLES else guess_role(name, [], "raster", meta),
        storage_key=key, source_metadata=meta, crs=crs, bounds=box(*bounds), feature_count=None,
    )
    db.add(layer)
    db.flush()
    return layer


def save_import(db: Session, project: Project, result: ImportResult, role: str | None,
                name: str | None, declared_crs: str | None) -> DataLayer:
    meta = {**result.metadata, "import_warnings": result.warnings}
    if result.layer_type == "vector":
        assert result.gdf is not None
        return save_vector_layer(db, project, result.gdf, name or result.name, "upload", role, meta)
    assert result.raster_path is not None
    force = result.crs if result.metadata.get("crs_assigned") else None
    try:
        return save_raster_layer(db, project, result.raster_path, name or result.name, "upload", role, meta,
                                 force_crs=force)
    finally:
        shutil.rmtree(result.raster_path.parent, ignore_errors=True)


def load_vector(layer: DataLayer) -> gpd.GeoDataFrame:
    if layer.layer_type != "vector":
        raise GeoToolError(f"La couche « {layer.name} » n'est pas vectorielle.")
    path = storage.resolve(layer.storage_key)
    if not path.exists():
        raise GeoToolError(f"Fichier de la couche « {layer.name} » introuvable.")
    gdf = gpd.read_file(path, engine="pyogrio")
    if gdf.crs is None:
        gdf = gdf.set_crs("EPSG:4326")
    return gdf


def raster_path(layer: DataLayer) -> Path:
    if layer.layer_type != "raster":
        raise GeoToolError(f"La couche « {layer.name} » n'est pas un raster.")
    path = storage.resolve(layer.storage_key)
    if not path.exists():
        raise GeoToolError(f"Fichier de la couche « {layer.name} » introuvable.")
    return path


def delete_layer(db: Session, layer: DataLayer) -> None:
    storage.delete_key(layer.storage_key)
    db.delete(layer)
