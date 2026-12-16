"""Schémas d'entrée validés des analyses (utilisés par l'API et par les outils agentiques)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

VectorOperation = Literal[
    "area", "distance", "buffer", "intersection", "union", "difference",
    "count", "clip", "within_distance", "validate",
]


class VectorParams(BaseModel):
    operation: VectorOperation
    layer_id: str | None = Field(default=None, description="Couche principale (absente pour 'area' = zone d'étude)")
    other_layer_id: str | None = None
    distance_m: float | None = Field(default=None, gt=0, le=50_000)
    repair: bool = False

    @model_validator(mode="after")
    def _check(self) -> VectorParams:
        needs_layer = {"buffer", "intersection", "union", "difference", "count", "clip", "within_distance",
                       "validate", "distance"}
        needs_other = {"intersection", "union", "difference", "within_distance", "distance"}
        needs_distance = {"buffer", "within_distance"}
        if self.operation in needs_layer and not self.layer_id:
            raise ValueError("layer_id est requis pour cette opération.")
        if self.operation in needs_other and not self.other_layer_id:
            raise ValueError("other_layer_id est requis pour cette opération.")
        if self.operation in needs_distance and not self.distance_m:
            raise ValueError("distance_m est requis pour cette opération.")
        return self


class TerrainParams(BaseModel):
    dem_layer_id: str
    operation: Literal["stats", "slope", "classify"] = "slope"
    thresholds: list[float] = Field(default_factory=lambda: [2.0, 5.0, 15.0], max_length=8)
    clip_to_zone: bool = True
    band: int = Field(default=1, ge=1, le=64)


class NdviParams(BaseModel):
    layer_id: str
    red_band: int | None = Field(default=None, ge=1, le=64)
    nir_band: int | None = Field(default=None, ge=1, le=64)
    clip_to_zone: bool = True


class ChangeParams(BaseModel):
    layer_a_id: str
    layer_b_id: str
    mode: Literal["ndvi", "band"] = "ndvi"
    band: int = Field(default=1, ge=1, le=64)
    threshold: float = Field(default=0.1, gt=0, le=1000)
    clip_to_zone: bool = True

    @model_validator(mode="after")
    def _distinct(self) -> ChangeParams:
        if self.layer_a_id == self.layer_b_id:
            raise ValueError("Les deux périodes doivent provenir de couches différentes.")
        return self


class FloodParams(BaseModel):
    dem_layer_id: str
    water_layer_id: str | None = None
    weights: dict[Literal["elevation", "slope", "distance_to_water"], float] | None = None
    thresholds: list[float] | None = Field(default=None, min_length=2, max_length=2)


PARAMS_BY_TYPE: dict[str, type[BaseModel]] = {
    "vector": VectorParams,
    "terrain": TerrainParams,
    "ndvi": NdviParams,
    "change-detection": ChangeParams,
    "flood-susceptibility": FloodParams,
}
