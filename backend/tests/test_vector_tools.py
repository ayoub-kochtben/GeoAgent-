"""Calculs vectoriels : CRS projeté, surfaces et distances vérifiées par des valeurs de référence."""

from __future__ import annotations

import geopandas as gpd
import pytest
from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import transform

from app.services.geospatial import vector
from app.services.geospatial.crs import metric_crs_for, utm_epsg_for_lonlat
from app.services.geospatial.vector import GeoToolError

TO_WGS = Transformer.from_crs("EPSG:32632", "EPSG:4326", always_xy=True).transform


def utm_square(x0: float, y0: float, side: float) -> Polygon:
    return transform(TO_WGS, box(x0, y0, x0 + side, y0 + side))


def test_utm_zone_for_sfax() -> None:
    assert utm_epsg_for_lonlat(10.76, 34.74) == 32632
    assert utm_epsg_for_lonlat(-70.0, -33.0) == 32719
    assert metric_crs_for(Point(10.76, 34.74)) == "EPSG:32632"


def test_area_of_1km_square_is_one_km2() -> None:
    sq = utm_square(600_000, 3_840_000, 1000)
    res = vector.area_perimeter(sq)
    assert res["metric_crs"] == "EPSG:32632"
    assert res["area_km2"] == pytest.approx(1.0, rel=1e-3)
    assert res["perimeter_m"] == pytest.approx(4000, rel=1e-3)


def test_area_is_not_computed_in_degrees() -> None:
    sq = box(10.7, 34.7, 10.8, 34.8)  # 0,01 °² ≈ 101 km² à cette latitude
    res = vector.area_perimeter(sq)
    assert 95 < res["area_km2"] < 105


def test_area_rejects_lines() -> None:
    with pytest.raises(GeoToolError):
        vector.area_perimeter(LineString([(10, 34), (10.1, 34.1)]))


def test_distance_meters() -> None:
    a = transform(TO_WGS, Point(600_000, 3_840_000))
    b = transform(TO_WGS, Point(603_000, 3_844_000))
    assert vector.distance_between(a, b)["distance_m"] == pytest.approx(5000, abs=5)


def test_buffer_area() -> None:
    line = transform(TO_WGS, LineString([(600_000, 3_840_000), (602_000, 3_840_000)]))
    gdf = gpd.GeoDataFrame(geometry=[line], crs="EPSG:4326")
    out = vector.buffer_layer(gdf, 100)
    area = vector.area_perimeter(out.union_all())["area_km2"]
    # 2000 m × 200 m + disque de 100 m ≈ 0,4314 km²
    assert area == pytest.approx(0.4314, rel=0.01)


def test_buffer_rejects_bad_distance() -> None:
    gdf = gpd.GeoDataFrame(geometry=[Point(10, 34)], crs="EPSG:4326")
    with pytest.raises(GeoToolError):
        vector.buffer_layer(gdf, -5)


def test_within_distance_and_count() -> None:
    road = transform(TO_WGS, LineString([(600_000, 3_840_000), (600_000, 3_842_000)]))
    pts = [transform(TO_WGS, Point(600_000 + d, 3_841_000)) for d in (100, 400, 600, 2000)]
    roads = gpd.GeoDataFrame(geometry=[road], crs="EPSG:4326")
    targets = gpd.GeoDataFrame({"n": range(4)}, geometry=pts, crs="EPSG:4326")
    sel, stats = vector.features_within_distance(targets, roads, 500)
    assert stats["selected_count"] == 2
    assert sorted(sel["distance_m"].round().tolist()) == [100, 400]

    zone = utm_square(599_000, 3_840_000, 1_500)  # contient x ∈ [599000, 600500]
    count = vector.count_in_zone(targets, zone)
    assert count["count"] == 2
    assert count["density_per_km2"] == pytest.approx(2 / 2.25, rel=1e-2)


def test_overlay_and_clip() -> None:
    a = gpd.GeoDataFrame(geometry=[utm_square(600_000, 3_840_000, 1000)], crs="EPSG:4326")
    b = gpd.GeoDataFrame(geometry=[utm_square(600_500, 3_840_000, 1000)], crs="EPSG:4326")
    inter = vector.overlay(a, b, "intersection")
    assert vector.area_perimeter(inter.union_all())["area_km2"] == pytest.approx(0.5, rel=1e-2)
    union = vector.overlay(a, b, "union")
    assert vector.area_perimeter(union.union_all())["area_km2"] == pytest.approx(1.5, rel=1e-2)
    diff = vector.overlay(a, b, "difference")
    assert vector.area_perimeter(diff.union_all())["area_km2"] == pytest.approx(0.5, rel=1e-2)
    clipped = vector.clip_to_zone(a, utm_square(600_000, 3_840_000, 500))
    assert vector.area_perimeter(clipped.union_all())["area_km2"] == pytest.approx(0.25, rel=1e-2)


def test_validate_and_repair() -> None:
    bowtie = Polygon([(0, 0), (1, 1), (1, 0), (0, 1), (0, 0)])
    gdf = gpd.GeoDataFrame(geometry=[bowtie, box(0, 0, 1, 1)], crs="EPSG:4326")
    _, report = vector.validate_geometries(gdf)
    assert report["invalid_count"] == 1 and report["repaired"] == 0
    fixed, report = vector.validate_geometries(gdf, repair=True)
    assert report["repaired"] == 1 and fixed.geometry.is_valid.all()
