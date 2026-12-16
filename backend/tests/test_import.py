"""Validation d'import : formats, signatures, ZIP Slip, Shapefile incomplet, CRS, géométries."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import geopandas as gpd
import pytest
from shapely.geometry import Polygon, box

from app.services.geospatial.importer import ImportValidationError, inspect_upload

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "samples"


def fc(geoms: list, crs: dict | None = None) -> bytes:
    doc = {"type": "FeatureCollection",
           "features": [{"type": "Feature", "geometry": g.__geo_interface__, "properties": {"i": i}}
                        for i, g in enumerate(geoms)]}
    if crs:
        doc["crs"] = crs
    return json.dumps(doc).encode()


def test_valid_geojson() -> None:
    res = inspect_upload("parcelles.geojson", fc([box(10.7, 34.7, 10.71, 34.71)]))
    assert res.layer_type == "vector" and res.feature_count == 1 and res.crs == "EPSG:4326"
    assert res.summary()["preview"]["features"]


def test_rejects_unknown_extension_and_fake_content() -> None:
    with pytest.raises(ImportValidationError):
        inspect_upload("script.exe", b"MZ....")
    with pytest.raises(ImportValidationError):
        inspect_upload("fake.gpkg", b"not a sqlite file")
    with pytest.raises(ImportValidationError):
        inspect_upload("fake.tif", b"%PDF-1.4")


def test_rejects_non_geojson_json() -> None:
    with pytest.raises(ImportValidationError, match="GeoJSON"):
        inspect_upload("data.json", b'{"hello": 1}')


def test_invalid_geometry_requires_repair() -> None:
    bowtie = Polygon([(10, 34), (10.1, 34.1), (10.1, 34), (10, 34.1), (10, 34)])
    with pytest.raises(ImportValidationError, match="invalide"):
        inspect_upload("bad.geojson", fc([bowtie]))
    res = inspect_upload("bad.geojson", fc([bowtie]), repair=True)
    assert res.metadata["repaired"] == 1 and any("réparée" in w for w in res.warnings)


def test_projected_coordinates_with_declared_crs_are_reprojected() -> None:
    data = fc([box(600_000, 3_840_000, 601_000, 3_841_000)],
              crs={"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::32632"}})
    res = inspect_upload("utm.geojson", data)
    assert res.metadata["source_crs"].endswith("32632")
    assert 10 < res.bounds[0] < 12 and 34 < res.bounds[1] < 35


def test_out_of_range_bounds_are_rejected() -> None:
    with pytest.raises(ImportValidationError, match="Emprise"):
        inspect_upload("wrong.geojson", fc([box(600_000, 3_840_000, 601_000, 3_841_000)]))


def _shapefile_zip(tmp_path: Path, drop: str | None = None, extra: dict[str, bytes] | None = None) -> bytes:
    gdf = gpd.GeoDataFrame({"n": [1]}, geometry=[box(10.7, 34.7, 10.71, 34.71)], crs="EPSG:4326")
    gdf.to_file(tmp_path / "parcels.shp")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in tmp_path.glob("parcels.*"):
            if drop and p.suffix == drop:
                continue
            z.write(p, p.name)
        for name, content in (extra or {}).items():
            z.writestr(name, content)
    return buf.getvalue()


def test_shapefile_zip(tmp_path: Path) -> None:
    res = inspect_upload("parcels.zip", _shapefile_zip(tmp_path))
    assert res.feature_count == 1


def test_shapefile_missing_dbf(tmp_path: Path) -> None:
    with pytest.raises(ImportValidationError, match="manquants"):
        inspect_upload("parcels.zip", _shapefile_zip(tmp_path, drop=".dbf"))


def test_zip_slip_is_blocked(tmp_path: Path) -> None:
    data = _shapefile_zip(tmp_path, extra={"../../evil.prj": b"x"})
    with pytest.raises(ImportValidationError, match="ZIP Slip"):
        inspect_upload("parcels.zip", data)


def test_zip_with_executable_is_blocked(tmp_path: Path) -> None:
    data = _shapefile_zip(tmp_path, extra={"run.bat": b"echo pwned"})
    with pytest.raises(ImportValidationError, match="non autorisé"):
        inspect_upload("parcels.zip", data)


def test_geotiff_inspection() -> None:
    res = inspect_upload("dem.tif", (SAMPLES / "sfax_dem_synthetic.tif").read_bytes())
    assert res.layer_type == "raster"
    assert res.metadata["native_crs"] == "EPSG:32632" and res.metadata["resolution"] == [30.0, 30.0]
    assert 10.6 < res.bounds[0] < 10.9


def test_size_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    with pytest.raises(ImportValidationError, match="volumineux"):
        inspect_upload("a.geojson", fc([box(10, 34, 10.1, 34.1)]))
