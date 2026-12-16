"""Recherche et import de scènes Sentinel-2 L2A via une API STAC publique.

Fournisseur par défaut : Earth Search (Element 84), sans clé, assets COG lisibles
par fenêtre HTTP. L'URL et la collection sont configurables (`STAC_SEARCH_URL`,
`STAC_COLLECTION`) ; un fournisseur exigeant des identifiants (ex. Copernicus
Data Space) se configure côté serveur, jamais dans le frontend.
"""

from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import rasterio
import rasterio.features
import rasterio.windows
from rasterio.warp import transform_geom
from rasterio.windows import from_bounds
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry

from app.core.config import get_settings
from app.services.geospatial.vector import GeoToolError


class ProviderUnavailable(GeoToolError):
    pass


def _asset(item: dict[str, Any], *names: str) -> dict[str, Any] | None:
    assets = item.get("assets", {})
    for n in names:
        if n in assets:
            return assets[n]
    return None


def _scale_offset(asset: dict[str, Any]) -> tuple[float, float]:
    bands = asset.get("raster:bands") or []
    if bands:
        return float(bands[0].get("scale", 0.0001)), float(bands[0].get("offset", 0.0))
    return 0.0001, 0.0


def summarize_item(item: dict[str, Any]) -> dict[str, Any]:
    props = item.get("properties", {})
    red, nir = _asset(item, "red", "B04"), _asset(item, "nir", "B08")
    return {
        "id": item.get("id"),
        "datetime": props.get("datetime"),
        "cloud_cover": props.get("eo:cloud_cover"),
        "platform": props.get("platform"),
        "mgrs_tile": props.get("s2:mgrs_tile") or props.get("grid:code"),
        "resolution_m": 10,
        "has_red_nir": bool(red and nir),
        "bbox": item.get("bbox"),
        "collection": item.get("collection"),
    }


def search_scenes(zone: BaseGeometry, start: date, end: date, max_cloud: float = 30.0,
                  limit: int = 10, client: httpx.Client | None = None) -> list[dict[str, Any]]:
    settings = get_settings()
    if not settings.satellite_enabled:
        raise ProviderUnavailable("La source satellite est désactivée sur ce serveur.")
    if end < start:
        raise GeoToolError("La date de fin précède la date de début.")
    body = {
        "collections": [settings.stac_collection],
        "intersects": mapping(zone),
        "datetime": f"{start.isoformat()}T00:00:00Z/{end.isoformat()}T23:59:59Z",
        "limit": max(1, min(limit, 50)),
        "query": {"eo:cloud_cover": {"lt": max_cloud}},
        "sortby": [{"field": "properties.eo:cloud_cover", "direction": "asc"}],
    }
    own = client is None
    client = client or httpx.Client(timeout=settings.external_timeout_s)
    try:
        resp = client.post(settings.stac_search_url, json=body)
        resp.raise_for_status()
        features = resp.json().get("features", [])
    except httpx.HTTPError as exc:
        raise ProviderUnavailable(f"Catalogue STAC indisponible ({type(exc).__name__}).") from exc
    finally:
        if own:
            client.close()
    return [summarize_item(f) | {"_item": f} for f in features]


def get_item(item_id: str, client: httpx.Client | None = None) -> dict[str, Any]:
    settings = get_settings()
    base = settings.stac_search_url.rsplit("/search", 1)[0]
    url = f"{base}/collections/{settings.stac_collection}/items/{item_id}"
    own = client is None
    client = client or httpx.Client(timeout=settings.external_timeout_s)
    try:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as exc:
        raise ProviderUnavailable(f"Scène introuvable ou catalogue indisponible ({type(exc).__name__}).") from exc
    finally:
        if own:
            client.close()


def download_red_nir(item: dict[str, Any], zone: BaseGeometry, out_dir: Path | None = None) -> tuple[Path, dict]:
    """Lit uniquement la fenêtre couvrant la zone dans les COG rouge (B04) et PIR (B08)."""
    red_a, nir_a = _asset(item, "red", "B04"), _asset(item, "nir", "B08")
    if not red_a or not nir_a:
        raise GeoToolError("Cette scène ne fournit pas les bandes rouge et proche infrarouge.")
    settings = get_settings()
    out = Path(tempfile.mkdtemp(prefix="geoagent-s2-", dir=out_dir)) / "red_nir.tif"
    env = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "GDAL_HTTP_TIMEOUT": str(int(settings.external_timeout_s)),
           "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.TIF"}
    try:
        with rasterio.Env(**env):
            arrays = []
            profile: dict[str, Any] = {}
            for asset in (red_a, nir_a):
                with rasterio.open(asset["href"]) as src:
                    zb = rasterio.features.bounds(transform_geom("EPSG:4326", src.crs, mapping(zone)))
                    window = from_bounds(*zb, transform=src.transform).round_offsets().round_lengths()
                    window = window.intersection(rasterio.windows.Window(0, 0, src.width, src.height))
                    if window.width * window.height > settings.max_raster_pixels:
                        raise GeoToolError("Zone trop grande pour un import satellite.")
                    arrays.append(src.read(1, window=window))
                    if not profile:
                        profile = {"crs": src.crs, "transform": src.window_transform(window), "nodata": src.nodata}
    except rasterio.errors.RasterioIOError as exc:
        raise ProviderUnavailable("Lecture des bandes satellite impossible (réseau ou accès).") from exc
    data = np.stack(arrays)
    with rasterio.open(out, "w", driver="GTiff", height=data.shape[1], width=data.shape[2], count=2,
                       dtype=data.dtype, crs=profile["crs"], transform=profile["transform"],
                       nodata=profile["nodata"] if profile["nodata"] is not None else 0, compress="deflate") as dst:
        dst.write(data)
        dst.set_band_description(1, "red (B04)")
        dst.set_band_description(2, "nir (B08)")
    scale, offset = _scale_offset(red_a)
    meta = summarize_item(item) | {"bands": {"red": 1, "nir": 2}, "scale": scale, "offset": offset,
                                   "provider": get_settings().stac_search_url, "live_source": True,
                                   "license": "Copernicus Sentinel data — licence ouverte Copernicus"}
    return out, meta
