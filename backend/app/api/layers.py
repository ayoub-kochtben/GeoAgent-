from __future__ import annotations

import shutil

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse, JSONResponse

from app.api.serializers import layer_out
from app.core.config import get_settings
from app.core.security import (
    CurrentUser,
    DbSession,
    audit,
    get_owned_layer,
    get_owned_project,
)
from app.models import DataLayer
from app.schemas.api import LayerOut, LayerPatch
from app.services import layers as layer_svc
from app.services import storage
from app.services.geospatial.importer import ImportValidationError, inspect_upload
from app.services.geospatial.vector import GeoToolError, to_feature_collection
from app.services.reports.render import raster_preview

router = APIRouter(tags=["layers"])


async def _read_limited(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Fichier trop volumineux (max {get_settings().max_upload_mb} Mo).")
    return data


@router.get("/projects/{project_id}/layers", response_model=list[LayerOut])
def list_layers(project_id: str, user: CurrentUser, db: DbSession) -> list[LayerOut]:
    project = get_owned_project(db, user, project_id)
    layers = db.query(DataLayer).filter(DataLayer.project_id == project.id).order_by(DataLayer.created_at).all()
    return [layer_out(l) for l in layers]


@router.post("/projects/{project_id}/layers/preview")
async def preview_upload(project_id: str, user: CurrentUser, db: DbSession, file: UploadFile = File(...),
                         crs: str | None = Form(None), repair: bool = Form(False)) -> dict:
    """Aperçu avant validation : rien n'est enregistré."""
    get_owned_project(db, user, project_id)
    data = await _read_limited(file)
    try:
        result = inspect_upload(file.filename or "upload", data, crs, repair)
    except ImportValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    if result.raster_path is not None:
        shutil.rmtree(result.raster_path.parent, ignore_errors=True)
    return result.summary()


@router.post("/projects/{project_id}/layers/upload", response_model=LayerOut, status_code=201)
async def upload_layer(project_id: str, user: CurrentUser, db: DbSession, file: UploadFile = File(...),
                       crs: str | None = Form(None), repair: bool = Form(False), role: str | None = Form(None),
                       name: str | None = Form(None)) -> LayerOut:
    project = get_owned_project(db, user, project_id)
    data = await _read_limited(file)
    try:
        result = inspect_upload(file.filename or "upload", data, crs, repair)
    except ImportValidationError as exc:
        raise HTTPException(422, str(exc)) from exc
    clean_name = (name or "").strip()[:160] or None
    layer = layer_svc.save_import(db, project, result, role, clean_name, crs)
    audit(db, user, "layer.upload", "layer", layer.id, project_id=project.id, layer_type=layer.layer_type,
          size=len(data))
    db.commit()
    return layer_out(layer)


@router.get("/layers/{layer_id}", response_model=LayerOut)
def get_layer(layer_id: str, user: CurrentUser, db: DbSession) -> LayerOut:
    return layer_out(get_owned_layer(db, user, layer_id))


@router.patch("/layers/{layer_id}", response_model=LayerOut)
def patch_layer(layer_id: str, body: LayerPatch, user: CurrentUser, db: DbSession) -> LayerOut:
    layer = get_owned_layer(db, user, layer_id)
    if body.name:
        layer.name = body.name.strip()
    if body.role:
        layer.role = body.role
    db.commit()
    return layer_out(layer)


@router.delete("/layers/{layer_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_layer(layer_id: str, user: CurrentUser, db: DbSession) -> Response:
    layer = get_owned_layer(db, user, layer_id)
    audit(db, user, "layer.delete", "layer", layer.id, project_id=layer.project_id)
    layer_svc.delete_layer(db, layer)
    db.commit()
    return Response(status_code=204)


@router.get("/layers/{layer_id}/geojson")
def layer_geojson(layer_id: str, user: CurrentUser, db: DbSession, download: bool = False) -> JSONResponse:
    layer = get_owned_layer(db, user, layer_id)
    try:
        fc = to_feature_collection(layer_svc.load_vector(layer))
    except GeoToolError as exc:
        raise HTTPException(400, str(exc)) from exc
    headers = {"Content-Disposition": f'attachment; filename="{layer.id}.geojson"'} if download else {}
    return JSONResponse(fc, headers=headers)


@router.get("/layers/{layer_id}/preview.png")
def layer_preview(layer_id: str, user: CurrentUser, db: DbSession) -> Response:
    layer = get_owned_layer(db, user, layer_id)
    try:
        png, bounds, legend = raster_preview(layer)
    except GeoToolError as exc:
        raise HTTPException(400, str(exc)) from exc
    import json

    return Response(png, media_type="image/png",
                    headers={"X-Bounds": json.dumps(bounds), "X-Legend": json.dumps(legend, ensure_ascii=True),
                             "Access-Control-Expose-Headers": "X-Bounds, X-Legend", "Cache-Control": "private, max-age=60"})


@router.get("/layers/{layer_id}/download")
def layer_download(layer_id: str, user: CurrentUser, db: DbSession) -> FileResponse:
    layer = get_owned_layer(db, user, layer_id)
    path = storage.resolve(layer.storage_key)
    if not path.exists():
        raise HTTPException(404, "Fichier introuvable.")
    ext = "tif" if layer.layer_type == "raster" else "geojson"
    media = "image/tiff" if ext == "tif" else "application/geo+json"
    return FileResponse(path, media_type=media, filename=f"{layer.id}.{ext}")


@router.get("/layers/{layer_id}/download.gpkg")
def layer_download_gpkg(layer_id: str, user: CurrentUser, db: DbSession) -> Response:
    import tempfile
    from pathlib import Path

    layer = get_owned_layer(db, user, layer_id)
    gdf = layer_svc.load_vector(layer)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "layer.gpkg"
        gdf.to_file(p, driver="GPKG", layer="layer", engine="pyogrio")
        data = p.read_bytes()
    return Response(data, media_type="application/geopackage+sqlite3",
                    headers={"Content-Disposition": f'attachment; filename="{layer.id}.gpkg"'})
