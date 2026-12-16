from __future__ import annotations

import shutil

from fastapi import APIRouter, HTTPException

from app.api.serializers import layer_out
from app.core.security import CurrentUser, DbSession, audit, get_owned_project
from app.schemas.api import LayerOut, SceneImportIn, SceneSearchIn
from app.services import layers as layer_svc
from app.services.geospatial.vector import GeoToolError
from app.services.satellite import stac

router = APIRouter(tags=["satellite"])


@router.post("/projects/{project_id}/satellite/search")
def search(project_id: str, body: SceneSearchIn, user: CurrentUser, db: DbSession) -> dict:
    project = get_owned_project(db, user, project_id)
    if project.study_area_geometry is None:
        raise HTTPException(422, "Définissez d'abord une zone d'étude.")
    try:
        scenes = stac.search_scenes(project.study_area_geometry, body.start, body.end, body.max_cloud, body.limit)
    except stac.ProviderUnavailable as exc:
        return {"available": False, "message": str(exc) + " Utilisez le projet de démonstration (données d'exemple).",
                "scenes": []}
    except GeoToolError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"available": True, "scenes": [{k: v for k, v in s.items() if k != "_item"} for s in scenes]}


@router.post("/projects/{project_id}/satellite/import", response_model=LayerOut, status_code=201)
def import_scene(project_id: str, body: SceneImportIn, user: CurrentUser, db: DbSession) -> LayerOut:
    project = get_owned_project(db, user, project_id)
    if project.study_area_geometry is None:
        raise HTTPException(422, "Définissez d'abord une zone d'étude.")
    try:
        item = stac.get_item(body.item_id)
        path, meta = stac.download_red_nir(item, project.study_area_geometry)
    except stac.ProviderUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except GeoToolError as exc:
        raise HTTPException(422, str(exc)) from exc
    try:
        name = body.name or f"Sentinel-2 {str(meta.get('datetime'))[:10]} (rouge+PIR)"
        layer = layer_svc.save_raster_layer(db, project, path, name, "provider", "satellite",
                                            {**meta, "origin": "Sentinel-2 L2A via STAC"})
    finally:
        shutil.rmtree(path.parent, ignore_errors=True)
    audit(db, user, "satellite.import", "layer", layer.id, item=body.item_id)
    db.commit()
    return layer_out(layer)
