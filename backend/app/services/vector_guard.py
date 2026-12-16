from __future__ import annotations

from rasterio.crs import CRS

from app.services.geospatial.vector import GeoToolError


def ensure_metric(crs: CRS) -> None:
    if crs.is_geographic:
        raise GeoToolError("Calcul de surface impossible sur un CRS géographique : reprojection requise.")
