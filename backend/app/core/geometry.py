"""Type de colonne géométrique portable.

- PostgreSQL/PostGIS : vraie colonne `geometry(Geometry, 4326)` (GeoAlchemy2), indexable GiST.
- SQLite (dev local / tests) : WKT dans une colonne texte.

Côté Python, la valeur est toujours un objet Shapely en EPSG:4326.
"""

from __future__ import annotations

from typing import Any

from shapely import wkb, wkt
from shapely.geometry.base import BaseGeometry
from sqlalchemy.types import Text, TypeDecorator


class Geometry(TypeDecorator):
    impl = Text
    cache_ok = True

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            from geoalchemy2 import Geometry as PGGeometry

            return dialect.type_descriptor(PGGeometry(geometry_type="GEOMETRY", srid=4326, spatial_index=False))
        return dialect.type_descriptor(Text())

    def bind_expression(self, bindvalue: Any) -> Any:
        return bindvalue

    def process_bind_param(self, value: BaseGeometry | None, dialect: Any) -> Any:
        if value is None:
            return None
        if dialect.name == "postgresql":
            return f"SRID=4326;{value.wkt}"
        return value.wkt

    def process_result_value(self, value: Any, dialect: Any) -> BaseGeometry | None:
        if value is None:
            return None
        if isinstance(value, str):
            if value.startswith("SRID="):
                value = value.split(";", 1)[1]
            try:
                return wkt.loads(value)
            except Exception:
                return wkb.loads(bytes.fromhex(value))
        data = getattr(value, "data", value)  # geoalchemy2 WKBElement
        if isinstance(data, memoryview):
            data = data.tobytes()
        if isinstance(data, str):
            return wkb.loads(bytes.fromhex(data))
        return wkb.loads(bytes(data))
