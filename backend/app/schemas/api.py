from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- auth
class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)

    @field_validator("password")
    @classmethod
    def _strength(cls, v: str) -> str:
        if not any(c.isdigit() for c in v) or not any(c.isalpha() for c in v):
            raise ValueError("Le mot de passe doit contenir des lettres et des chiffres.")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(ORM):
    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


# ---------------------------------------------------------------- géométrie
def geometry_from_geojson(value: dict[str, Any] | None) -> BaseGeometry | None:
    if value is None:
        return None
    if value.get("type") == "Feature":
        value = value.get("geometry") or {}
    if value.get("type") == "FeatureCollection":
        from shapely.ops import unary_union

        geoms = [shape(f["geometry"]) for f in value.get("features", []) if f.get("geometry")]
        if not geoms:
            raise ValueError("FeatureCollection vide.")
        geom = unary_union(geoms)
    else:
        try:
            geom = shape(value)
        except Exception as exc:
            raise ValueError("Géométrie GeoJSON invalide.") from exc
    if geom.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("La zone d'étude doit être un polygone.")
    if not geom.is_valid:
        from shapely import make_valid

        geom = make_valid(geom)
    minx, miny, maxx, maxy = geom.bounds
    if not (-180 <= minx <= maxx <= 180 and -90 <= miny <= maxy <= 90):
        raise ValueError("Coordonnées hors limites WGS84 (lon/lat attendus).")
    if (maxx - minx) * (maxy - miny) > 400:
        raise ValueError("Zone d'étude trop étendue (limite ≈ 20° × 20°).")
    return geom


# ---------------------------------------------------------------- projets
class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=4000)
    study_area: dict[str, Any] | None = None


class ProjectPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=4000)
    study_area: dict[str, Any] | None = None
    clear_study_area: bool = False


class ProjectOut(BaseModel):
    id: str
    name: str
    description: str
    crs: str
    is_demo: bool
    study_area: dict[str, Any] | None
    study_area_km2: float | None = None
    layer_count: int = 0
    run_count: int = 0
    created_at: datetime
    updated_at: datetime


class Page(BaseModel):
    items: list[Any]
    total: int
    page: int
    size: int


# ---------------------------------------------------------------- couches
class LayerOut(BaseModel):
    id: str
    project_id: str
    name: str
    layer_type: str
    source_type: str
    role: str
    crs: str
    bounds: list[float] | None
    feature_count: int | None
    source_metadata: dict[str, Any]
    created_at: datetime


class LayerPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    role: Literal["buildings", "roads", "water", "dem", "satellite", "landcover", "boundary", "result", "other"] | None = None


# ---------------------------------------------------------------- analyses
class RunOut(ORM):
    id: str
    project_id: str
    analysis_type: str
    algorithm_version: str
    status: str
    progress: float
    steps: list[dict[str, Any]]
    parameters: dict[str, Any]
    input_layer_ids: list[str]
    output_layer_ids: list[str]
    result: dict[str, Any]
    warnings: list[str]
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
    title: str = ""
    facts: list[str] = []


# ---------------------------------------------------------------- assistant
class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None
    period_start: date | None = None
    period_end: date | None = None


class MessageOut(ORM):
    id: str
    role: str
    content: str
    tool_metadata: dict[str, Any]
    created_at: datetime


class ConversationOut(BaseModel):
    id: str
    project_id: str
    created_at: datetime
    messages: list[MessageOut]


# ---------------------------------------------------------------- rapports
class ReportIn(BaseModel):
    analysis_run_id: str | None = None
    title: str | None = Field(default=None, max_length=200)
    question: str = Field(default="", max_length=2000)


class ReportOut(ORM):
    id: str
    project_id: str
    analysis_run_id: str | None
    title: str
    question: str
    status: str
    error_message: str | None
    created_at: datetime


# ---------------------------------------------------------------- satellite
class SceneSearchIn(BaseModel):
    start: date
    end: date
    max_cloud: float = Field(default=30, ge=0, le=100)
    limit: int = Field(default=10, ge=1, le=50)


class SceneImportIn(BaseModel):
    item_id: str = Field(min_length=3, max_length=200, pattern=r"^[A-Za-z0-9_\-\.]+$")
    name: str | None = Field(default=None, max_length=160)


class AdminUserPatch(BaseModel):
    role: Literal["user", "admin"] | None = None
    is_active: bool | None = None


def geom_to_geojson(geom: BaseGeometry | None) -> dict[str, Any] | None:
    return mapping(geom) if geom is not None else None
