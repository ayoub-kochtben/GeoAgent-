"""Raster : petits fichiers de référence générés en mémoire (pente, NDVI, NoData, changements, inondation)."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pytest
from rasterio.crs import CRS
from rasterio.transform import from_origin
from shapely.geometry import LineString, box

from app.services.geospatial import flood
from app.services.geospatial.vector import GeoToolError
from app.services.raster import core as rc
from app.services.satellite import indices

UTM = CRS.from_epsg(32632)


def plane(rows: int = 50, cols: int = 50, res: float = 10.0, dz_dx: float = 0.1) -> rc.Grid:
    x = np.arange(cols) * res
    dem = np.tile(x * dz_dx, (rows, 1)).astype("float64")
    return rc.Grid(dem[np.newaxis], from_origin(600_000, 3_840_000, res, res), UTM)


def test_slope_of_inclined_plane() -> None:
    g = plane(dz_dx=0.1)  # tan(pente) = 0,1 → 5,71°
    s = rc.slope_degrees(g)
    assert np.nanmean(s[5:-5, 5:-5]) == pytest.approx(np.degrees(np.arctan(0.1)), abs=0.01)


def test_slope_requires_projected_crs() -> None:
    g = rc.Grid(np.zeros((1, 5, 5)), from_origin(10, 35, 0.001, 0.001), CRS.from_epsg(4326))
    with pytest.raises(GeoToolError):
        rc.slope_degrees(g)


def test_classify_and_nodata() -> None:
    v = np.array([[1.0, 3.0], [np.nan, 20.0]])
    c = rc.classify(v, [2, 5, 15])
    assert c.tolist() == [[1, 2], [0, 4]]
    with pytest.raises(GeoToolError):
        rc.classify(v, [5, 2])


def test_ndvi_formula_nodata_and_zero_division() -> None:
    red = np.array([[0.1, 0.0, np.nan, 0.2]])
    nir = np.array([[0.5, 0.0, 0.3, 0.2]])
    out = indices.ndvi(red, nir)
    assert out[0, 0] == pytest.approx((0.5 - 0.1) / 0.6)
    assert np.isnan(out[0, 1])  # 0/0
    assert np.isnan(out[0, 2])  # NoData
    assert out[0, 3] == pytest.approx(0.0)


def test_ndvi_scale_offset() -> None:
    out = indices.ndvi(np.array([[2000.0]]), np.array([[6000.0]]), scale=0.0001, offset=-0.1)
    assert out[0, 0] == pytest.approx((0.5 - 0.1) / (0.5 + 0.1))


def test_change_detection_classes_and_alignment() -> None:
    a = rc.Grid(np.zeros((1, 20, 20)), from_origin(600_000, 3_840_000, 10, 10), UTM)
    bdata = np.zeros((1, 10, 10))
    bdata[0, :5, :5] = -0.5
    bdata[0, 5:, 5:] = 0.5
    b = rc.Grid(bdata, from_origin(600_000, 3_840_000, 20, 20), UTM)  # résolution différente
    _, classes, stats = indices.change_detection(a, b, 0.2)
    assert stats["resampled_b_to_a"] is True
    by_label = {c["label"]: c for c in stats["classes"]}
    assert by_label["Diminution potentielle"]["area_m2"] > 0
    assert by_label["Augmentation potentielle"]["area_m2"] > 0
    assert by_label["Stable"]["share"] > 0.4


def test_read_grid_clip_and_write(tmp_path: Path) -> None:
    g = plane()
    path = rc.write_grid(tmp_path / "dem.tif", g.data, g.transform, g.crs)
    from pyproj import Transformer

    t = Transformer.from_crs(32632, 4326, always_xy=True).transform
    from shapely.ops import transform

    zone = transform(t, box(600_100, 3_839_700, 600_300, 3_839_900))
    clipped = rc.read_grid(path, zone, [1])
    assert clipped.shape[0] <= 25 and clipped.shape[1] <= 25
    assert np.isfinite(clipped.data).sum() > 0
    far = box(0, 0, 0.1, 0.1)
    with pytest.raises(GeoToolError):
        rc.read_grid(path, far, [1])


def test_flood_susceptibility_logic() -> None:
    rows = cols = 60
    res = 30.0
    x = np.arange(cols)
    dem = np.tile(x * 0.5, (rows, 1)) + 5  # altitude croissante vers l'est
    grid = rc.Grid(dem[np.newaxis].astype("float64"), from_origin(600_000, 3_840_000, res, res), UTM)
    river = gpd.GeoDataFrame(geometry=[LineString([(600_000 + 15, 3_840_000), (600_000 + 15, 3_838_200)])],
                             crs="EPSG:32632")
    out = flood.compute(grid, river)
    classes, s = out["classes"], out["summary"]
    assert classes[:, :5].mean() > classes[:, -5:].mean()  # bas + proche rivière → plus susceptible
    assert set(np.unique(classes)) <= {1, 2, 3}
    assert sum(c["share"] for c in s["class_areas"]) == pytest.approx(1.0, abs=1e-3)
    assert s["weights_effective"] == {"elevation": 0.35, "slope": 0.3, "distance_to_water": 0.35}
    assert "ne constitue pas une prévision" in s["disclaimer"]


def test_flood_without_water_renormalizes_and_warns() -> None:
    grid = plane(dz_dx=0.05)
    grid = rc.Grid(grid.data + 2, grid.transform, grid.crs)
    out = flood.compute(grid, None)
    s = out["summary"]
    assert set(s["factors_used"]) == {"elevation", "slope"}
    assert sum(s["weights_effective"].values()) == pytest.approx(1.0, abs=1e-3)
    assert s["confidence"] == "faible" and s["warnings"]


def test_flood_refuses_without_valid_dem() -> None:
    g = rc.Grid(np.full((1, 4, 4), np.nan), from_origin(600_000, 3_840_000, 30, 30), UTM)
    with pytest.raises(GeoToolError):
        flood.compute(g, None)


def test_continuous_legend_ends_are_distinct() -> None:
    from types import SimpleNamespace

    from app.services.reports.render import colorize

    layer = SimpleNamespace(source_metadata={"palette": "ndvi"}, role="result")
    _, legend = colorize(layer, np.linspace(-0.2, 0.9, 100).reshape(10, 10))  # type: ignore[arg-type]
    assert len(legend) == 5 and legend[0]["color"] != legend[-1]["color"]
