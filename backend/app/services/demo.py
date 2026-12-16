"""Création d'un projet de démonstration à partir de data/samples (données synthétiques étiquetées)."""

from __future__ import annotations

import json
from typing import Any

import geopandas as gpd
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Project, User
from app.services import layers as layer_svc
from app.services.geospatial.vector import GeoToolError


def catalog() -> list[dict[str, Any]]:
    path = get_settings().samples_dir / "catalog.json"
    if not path.exists():
        raise GeoToolError("Jeu de démonstration absent : lancez `python -m scripts.generate_demo_data`.")
    return json.loads(path.read_text(encoding="utf-8"))


def create_demo_project(db: Session, user: User) -> Project:
    samples = get_settings().samples_dir
    entries = catalog()
    zone_entry = next(e for e in entries if e["role"] == "boundary")
    zone = gpd.read_file(samples / zone_entry["file"]).to_crs("EPSG:4326").union_all()
    project = Project(owner_id=user.id, name="Démo Sfax — données synthétiques", is_demo=True,
                      description="Projet de démonstration : toutes les couches sont SYNTHÉTIQUES et ne décrivent pas "
                                  "le terrain réel. Elles servent à illustrer les analyses.",
                      study_area_geometry=zone)
    db.add(project)
    db.flush()
    for e in entries:
        if e["role"] == "boundary":
            continue
        meta = {k: e[k] for k in ("source", "license", "created", "limits", "synthetic", "date", "bands", "scale")
                if k in e}
        meta["origin"] = "Échantillon synthétique GeoAgent"
        path = samples / e["file"]
        if path.suffix == ".tif":
            layer_svc.save_raster_layer(db, project, path, e["name"], "sample", e["role"], meta, move=False)
        else:
            layer_svc.save_vector_layer(db, project, gpd.read_file(path), e["name"], "sample", e["role"], meta)
    db.commit()
    return project
