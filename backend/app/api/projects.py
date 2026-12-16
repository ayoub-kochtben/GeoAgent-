from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import func

from app.api.serializers import project_out
from app.core.security import CurrentUser, DbSession, audit, get_owned_project
from app.models import Project
from app.schemas.api import (
    Page,
    ProjectIn,
    ProjectOut,
    ProjectPatch,
    geom_to_geojson,
    geometry_from_geojson,
)
from app.services import storage

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=Page)
def list_projects(user: CurrentUser, db: DbSession, page: int = Query(1, ge=1), size: int = Query(20, ge=1, le=100),
                  q: str | None = Query(None, max_length=100)) -> Page:
    query = db.query(Project).filter(Project.owner_id == user.id)
    if q:
        query = query.filter(Project.name.ilike(f"%{q}%"))
    total = query.with_entities(func.count(Project.id)).scalar() or 0
    items = query.order_by(Project.updated_at.desc()).offset((page - 1) * size).limit(size).all()
    return Page(items=[project_out(db, p) for p in items], total=total, page=page, size=size)


@router.post("", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, user: CurrentUser, db: DbSession) -> ProjectOut:
    try:
        geom = geometry_from_geojson(body.study_area)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    project = Project(owner_id=user.id, name=body.name.strip(), description=body.description,
                      study_area_geometry=geom)
    db.add(project)
    db.flush()
    audit(db, user, "project.create", "project", project.id)
    db.commit()
    return project_out(db, project)


@router.get("/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, user: CurrentUser, db: DbSession) -> ProjectOut:
    return project_out(db, get_owned_project(db, user, project_id))


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(project_id: str, body: ProjectPatch, user: CurrentUser, db: DbSession) -> ProjectOut:
    project = get_owned_project(db, user, project_id)
    if body.name is not None:
        project.name = body.name.strip()
    if body.description is not None:
        project.description = body.description
    if body.clear_study_area:
        project.study_area_geometry = None
    elif body.study_area is not None:
        try:
            project.study_area_geometry = geometry_from_geojson(body.study_area)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
    audit(db, user, "project.update", "project", project.id,
          fields=[k for k, v in body.model_dump(exclude_none=True).items() if v is not False])
    db.commit()
    db.refresh(project)
    return project_out(db, project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: str, user: CurrentUser, db: DbSession) -> Response:
    project = get_owned_project(db, user, project_id)
    pid = project.id
    db.delete(project)
    audit(db, user, "project.delete", "project", pid)
    db.commit()
    storage.delete_project_files(pid)
    return Response(status_code=204)


@router.get("/{project_id}/study-area.geojson")
def export_study_area(project_id: str, user: CurrentUser, db: DbSession) -> JSONResponse:
    project = get_owned_project(db, user, project_id)
    if project.study_area_geometry is None:
        raise HTTPException(404, "Aucune zone d'étude.")
    fc = {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": geom_to_geojson(
        project.study_area_geometry), "properties": {"project": project.name, "crs": "EPSG:4326"}}]}
    return JSONResponse(fc, headers={"Content-Disposition": f'attachment; filename="zone-{project.id}.geojson"'})
