"""Choix d'un système projeté pour les mesures métriques.

On ne calcule jamais de mètres sur des degrés : toute surface/distance passe par
la zone UTM WGS84 contenant le centroïde de l'objet (EPSG:326xx nord / 327xx sud).
Pour Sfax (≈10,76° E, 34,74° N) on obtient EPSG:32632 (UTM 32N).
"""

from __future__ import annotations

from shapely.geometry.base import BaseGeometry

WGS84 = "EPSG:4326"


def utm_epsg_for_lonlat(lon: float, lat: float) -> int:
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError("Coordonnées hors limites WGS84.")
    zone = min(int((lon + 180) // 6) + 1, 60)
    return (32600 if lat >= 0 else 32700) + zone


def metric_crs_for(geom: BaseGeometry) -> str:
    c = geom.centroid if not geom.is_empty else None
    if c is None:
        raise ValueError("Géométrie vide.")
    return f"EPSG:{utm_epsg_for_lonlat(c.x, c.y)}"
