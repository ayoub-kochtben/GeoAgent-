"""Import sécurisé de données géographiques.

Contrôles : extension + signature réelle, taille, ZIP Slip / bombes ZIP, fichiers
Shapefile obligatoires, CRS détecté ou fourni, géométries valides, nombre d'entités,
emprise plausible. Aucun fichier importé n'est exécuté ; les vecteurs sont
normalisés en GeoJSON EPSG:4326, les rasters conservés en GeoTIFF.
"""

from __future__ import annotations

import io
import json
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import geopandas as gpd
import rasterio
import rasterio.crs
from pyproj import CRS
from pyproj.exceptions import CRSError
from rasterio.warp import transform_bounds
from shapely.geometry import box

from app.core.config import get_settings
from app.services.geospatial.crs import WGS84
from app.services.geospatial.vector import (
    GeoToolError,
    to_feature_collection,
    validate_geometries,
)

VECTOR_EXT = {".geojson", ".json", ".gpkg", ".zip"}
RASTER_EXT = {".tif", ".tiff"}
SHP_REQUIRED = {".shp", ".shx", ".dbf"}
SHP_ALLOWED = SHP_REQUIRED | {".prj", ".cpg", ".qix", ".sbn", ".sbx", ".xml"}

ROLE_KEYWORDS = {
    "buildings": ("batiment", "bâtiment", "building", "bati", "bâti"),
    "roads": ("route", "road", "rue", "street", "voirie", "highway"),
    "water": ("riviere", "rivière", "river", "oued", "wadi", "cours", "water", "hydro", "stream"),
    "dem": ("dem", "mnt", "altitude", "elevation", "srtm", "terrain"),
    "satellite": ("sentinel", "ndvi", "landsat", "satellite", "s2", "image"),
    "landcover": ("landcover", "occupation", "land_cover", "occsol"),
    "boundary": ("limite", "boundary", "admin", "commune", "gouvernorat", "zone"),
}


class ImportValidationError(ValueError):
    pass


@dataclass
class ImportResult:
    layer_type: str
    name: str
    crs: str
    bounds: tuple[float, float, float, float]
    feature_count: int | None = None
    geometry_types: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    gdf: gpd.GeoDataFrame | None = None
    raster_path: Path | None = None
    preview: dict[str, Any] | None = None

    def summary(self) -> dict[str, Any]:
        return {
            "layer_type": self.layer_type,
            "name": self.name,
            "crs": self.crs,
            "bounds": list(self.bounds),
            "feature_count": self.feature_count,
            "geometry_types": self.geometry_types,
            "warnings": self.warnings,
            "metadata": self.metadata,
            "suggested_role": guess_role(self.name, self.geometry_types, self.layer_type, self.metadata),
            "preview": self.preview,
        }


def guess_role(name: str, geometry_types: list[str], layer_type: str, metadata: dict[str, Any]) -> str:
    low = name.lower()
    for role, words in ROLE_KEYWORDS.items():
        if any(w in low for w in words):
            return role
    if layer_type == "raster":
        return "satellite" if metadata.get("band_count", 1) >= 2 else "dem"
    if geometry_types and all("Line" in g for g in geometry_types):
        return "roads"
    return "other"


def _check_signature(ext: str, head: bytes) -> None:
    if ext in {".geojson", ".json"}:
        if head.lstrip()[:1] not in (b"{", b"["):
            raise ImportValidationError("Le contenu ne correspond pas à du JSON/GeoJSON.")
    elif ext == ".gpkg":
        if not head.startswith(b"SQLite format 3\x00"):
            raise ImportValidationError("Le fichier n'est pas un GeoPackage valide.")
    elif ext == ".zip":
        if not head.startswith(b"PK\x03\x04"):
            raise ImportValidationError("Le fichier n'est pas une archive ZIP valide.")
    elif ext in RASTER_EXT:
        if head[:4] not in (b"II*\x00", b"MM\x00*", b"II+\x00", b"MM\x00+"):
            raise ImportValidationError("Le fichier n'est pas un GeoTIFF valide.")


def _resolve_crs(declared: str | None) -> CRS | None:
    if not declared:
        return None
    try:
        return CRS.from_user_input(declared)
    except CRSError as exc:
        raise ImportValidationError(f"Système de coordonnées inconnu : {declared}") from exc


def _safe_extract_shapefile(data: bytes, target: Path) -> Path:
    settings = get_settings()
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ImportValidationError("Archive ZIP corrompue.") from exc
    members = [m for m in archive.infolist() if not m.is_dir()]
    if len(members) > settings.max_zip_members:
        raise ImportValidationError("L'archive contient trop de fichiers.")
    total = sum(m.file_size for m in members)
    if total > settings.max_zip_uncompressed_mb * 1024 * 1024:
        raise ImportValidationError("L'archive décompressée dépasse la taille autorisée.")
    for m in members:
        p = PurePosixPath(m.filename.replace("\\", "/"))
        if p.is_absolute() or ".." in p.parts or ":" in m.filename:
            raise ImportValidationError("Chemin dangereux détecté dans l'archive (ZIP Slip).")
        if m.compress_size and m.file_size / m.compress_size > 200:
            raise ImportValidationError("Taux de compression suspect (bombe ZIP).")
        if p.suffix.lower() not in SHP_ALLOWED:
            raise ImportValidationError(f"Fichier non autorisé dans l'archive : {p.name}")
    stems: dict[str, set[str]] = {}
    for m in members:
        p = PurePosixPath(m.filename.replace("\\", "/"))
        stems.setdefault(p.stem, set()).add(p.suffix.lower())
    shp_stems = [s for s, exts in stems.items() if ".shp" in exts]
    if len(shp_stems) != 1:
        raise ImportValidationError("L'archive doit contenir exactement un Shapefile (.shp).")
    stem = shp_stems[0]
    missing = SHP_REQUIRED - stems[stem]
    if missing:
        raise ImportValidationError(f"Fichiers Shapefile manquants : {', '.join(sorted(missing))}")
    for m in members:
        p = PurePosixPath(m.filename.replace("\\", "/"))
        # Noms générés côté serveur : on n'utilise jamais le chemin fourni.
        out = target / f"layer{p.suffix.lower()}"
        with archive.open(m) as src, open(out, "wb") as dst:
            shutil.copyfileobj(src, dst)
    return target / "layer.shp"


def _finalize_vector(gdf: gpd.GeoDataFrame, name: str, declared: CRS | None, repair: bool,
                     extra_warnings: list[str]) -> ImportResult:
    settings = get_settings()
    warnings = list(extra_warnings)
    if gdf.empty:
        raise ImportValidationError("La couche ne contient aucune entité.")
    if len(gdf) > settings.max_features:
        raise ImportValidationError(f"Trop d'entités ({len(gdf)} > {settings.max_features}).")
    if gdf.crs is None:
        if declared is None:
            raise ImportValidationError(
                "Système de coordonnées non détecté : précisez-le (ex. EPSG:4326 ou EPSG:32632)."
            )
        gdf = gdf.set_crs(declared)
        warnings.append(f"CRS absent du fichier : {declared.to_string()} appliqué à la demande.")
    source_crs = gdf.crs.to_string()
    gdf, report = validate_geometries(gdf, repair=repair)
    if report["invalid_count"] and not repair:
        raise ImportValidationError(
            f"{report['invalid_count']} géométrie(s) invalide(s). Relancez avec la réparation contrôlée."
        )
    if report["repaired"]:
        warnings.append(f"{report['repaired']} géométrie(s) réparée(s) avec make_valid.")
    if report["empty_count"]:
        warnings.append(f"{report['empty_count']} géométrie(s) vide(s) ignorée(s).")
    try:
        gdf = gdf.to_crs(WGS84)
    except Exception as exc:  # pragma: no cover - dépend de PROJ
        raise ImportValidationError("Reprojection vers EPSG:4326 impossible.") from exc
    minx, miny, maxx, maxy = (float(v) for v in gdf.total_bounds)
    if not (-180 <= minx <= maxx <= 180 and -90 <= miny <= maxy <= 90):
        raise ImportValidationError("Emprise hors limites : le CRS déclaré est probablement erroné.")
    # Les colonnes non sérialisables (listes, objets) sont converties en texte.
    for col in gdf.columns:
        if col != "geometry" and gdf[col].dtype == object:
            gdf[col] = gdf[col].map(lambda v: v if v is None or isinstance(v, (str, int, float, bool)) else str(v))
    types = sorted(set(gdf.geom_type.dropna()))
    return ImportResult(
        layer_type="vector", name=name, crs=WGS84, bounds=(minx, miny, maxx, maxy),
        feature_count=int(len(gdf)), geometry_types=types, warnings=warnings,
        metadata={"source_crs": source_crs, "columns": [c for c in gdf.columns if c != "geometry"][:50],
                  **report},
        gdf=gdf, preview=to_feature_collection(gdf, limit=200),
    )


def _inspect_raster(path: Path, name: str, declared: CRS | None) -> ImportResult:
    settings = get_settings()
    warnings: list[str] = []
    try:
        with rasterio.open(path) as src:
            if src.width * src.height > settings.max_raster_pixels:
                raise ImportValidationError("Raster trop volumineux pour cette instance.")
            crs = src.crs
            if crs is None:
                if declared is None:
                    raise ImportValidationError("Le raster n'a pas de CRS : précisez-le.")
                crs = rasterio.crs.CRS.from_user_input(declared.to_string())
                warnings.append(f"CRS absent : {declared.to_string()} appliqué à la demande.")
            bounds = transform_bounds(crs, WGS84, *src.bounds, densify_pts=21)
            res = src.res
            meta = {
                "band_count": src.count,
                "width": src.width,
                "height": src.height,
                "dtype": src.dtypes[0],
                "nodata": src.nodata,
                "resolution": [abs(res[0]), abs(res[1])],
                "resolution_unit": "degree" if crs.is_geographic else "metre",
                "native_crs": crs.to_string(),
                "band_descriptions": [d for d in src.descriptions],
                "tags": {k: v for k, v in src.tags().items() if len(str(v)) < 200},
                "crs_assigned": src.crs is None,
            }
    except rasterio.errors.RasterioIOError as exc:
        raise ImportValidationError("GeoTIFF illisible.") from exc
    if src.nodata is None:
        warnings.append("Aucune valeur NoData déclarée dans le raster.")
    return ImportResult(layer_type="raster", name=name, crs=meta["native_crs"], bounds=tuple(bounds),
                        warnings=warnings, metadata=meta, raster_path=path,
                        preview={"type": "Feature", "geometry": box(*bounds).__geo_interface__,
                                 "properties": {"kind": "raster-footprint"}})


def inspect_upload(filename: str, data: bytes, declared_crs: str | None = None,
                   repair: bool = False, workdir: Path | None = None) -> ImportResult:
    """Valide et lit un fichier importé. `workdir` reçoit les fichiers temporaires (raster)."""
    settings = get_settings()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise ImportValidationError(f"Fichier trop volumineux (max {settings.max_upload_mb} Mo).")
    if not data:
        raise ImportValidationError("Fichier vide.")
    ext = Path(filename).suffix.lower()
    if ext not in VECTOR_EXT | RASTER_EXT:
        raise ImportValidationError("Format non supporté (GeoJSON, GeoPackage, Shapefile ZIP, GeoTIFF).")
    _check_signature(ext, data[:16])
    declared = _resolve_crs(declared_crs)
    name = Path(filename).stem[:120] or "couche"

    tmp = Path(tempfile.mkdtemp(prefix="geoagent-import-", dir=workdir))
    try:
        if ext in RASTER_EXT:
            path = tmp / "raster.tif"
            path.write_bytes(data)
            return _inspect_raster(path, name, declared)
        extra: list[str] = []
        if ext in {".geojson", ".json"}:
            try:
                doc = json.loads(data.decode("utf-8-sig"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ImportValidationError("JSON invalide.") from exc
            if not isinstance(doc, dict) or doc.get("type") not in {"FeatureCollection", "Feature"}:
                raise ImportValidationError("Le JSON n'est pas un GeoJSON (Feature/FeatureCollection).")
            if "crs" not in doc and declared is None:
                declared = CRS.from_epsg(4326)  # RFC 7946 : GeoJSON = WGS84 par défaut
            src_path = tmp / "layer.geojson"
            src_path.write_bytes(data)
        elif ext == ".gpkg":
            src_path = tmp / "layer.gpkg"
            src_path.write_bytes(data)
            import pyogrio

            layers = pyogrio.list_layers(src_path)
            if len(layers) == 0:
                raise ImportValidationError("Le GeoPackage ne contient aucune couche.")
            if len(layers) > 1:
                extra.append(f"GeoPackage multi-couches : seule « {layers[0][0]} » est importée.")
        else:
            src_path = _safe_extract_shapefile(data, tmp)
            if not (tmp / "layer.prj").exists():
                extra.append("Fichier .prj absent.")
        try:
            gdf = gpd.read_file(src_path, engine="pyogrio")
        except Exception as exc:
            raise ImportValidationError(f"Lecture impossible : {type(exc).__name__}") from exc
        if gdf.crs is None and declared is not None and ext in {".geojson", ".json"}:
            gdf = gdf.set_crs(declared)
        return _finalize_vector(gdf, name, declared if gdf.crs is None else None, repair, extra)
    except GeoToolError as exc:
        raise ImportValidationError(str(exc)) from exc
    finally:
        if ext not in RASTER_EXT:
            shutil.rmtree(tmp, ignore_errors=True)
