from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from app.api.serializers import run_out
from app.core.db import session_factory
from app.core.security import CurrentUser, DbSession, audit, get_owned_project
from app.models import AnalysisRun, User
from app.schemas.analysis import (
    ChangeParams,
    FloodParams,
    NdviParams,
    TerrainParams,
    VectorParams,
)
from app.schemas.api import Page, RunOut
from app.services.analysis import runner
from app.services.geospatial.vector import GeoToolError

router = APIRouter(tags=["analysis"])


def _start(project_id: str, analysis_type: str, params: dict[str, Any], user: User, db: Any) -> RunOut:
    project = get_owned_project(db, user, project_id)
    try:
        run = runner.create_run(db, project, user, analysis_type, params)
    except (ValidationError, GeoToolError) as exc:
        raise HTTPException(422, str(exc)) from exc
    audit(db, user, f"analysis.{analysis_type}", "analysis_run", run.id, project_id=project.id)
    db.commit()
    runner.submit(run.id)
    db.expire_all()
    return run_out(db.get(AnalysisRun, run.id))  # type: ignore[arg-type]


@router.post("/projects/{project_id}/analysis/vector", response_model=RunOut, status_code=202)
def analysis_vector(project_id: str, body: VectorParams, user: CurrentUser, db: DbSession) -> RunOut:
    return _start(project_id, "vector", body.model_dump(), user, db)


@router.post("/projects/{project_id}/analysis/terrain", response_model=RunOut, status_code=202)
def analysis_terrain(project_id: str, body: TerrainParams, user: CurrentUser, db: DbSession) -> RunOut:
    return _start(project_id, "terrain", body.model_dump(), user, db)


@router.post("/projects/{project_id}/analysis/ndvi", response_model=RunOut, status_code=202)
def analysis_ndvi(project_id: str, body: NdviParams, user: CurrentUser, db: DbSession) -> RunOut:
    return _start(project_id, "ndvi", body.model_dump(), user, db)


@router.post("/projects/{project_id}/analysis/change-detection", response_model=RunOut, status_code=202)
def analysis_change(project_id: str, body: ChangeParams, user: CurrentUser, db: DbSession) -> RunOut:
    return _start(project_id, "change-detection", body.model_dump(), user, db)


@router.post("/projects/{project_id}/analysis/flood-susceptibility", response_model=RunOut, status_code=202)
def analysis_flood(project_id: str, body: FloodParams, user: CurrentUser, db: DbSession) -> RunOut:
    return _start(project_id, "flood-susceptibility", body.model_dump(), user, db)


@router.get("/projects/{project_id}/analysis", response_model=Page)
def list_runs(project_id: str, user: CurrentUser, db: DbSession, page: int = Query(1, ge=1),
              size: int = Query(20, ge=1, le=100), analysis_type: str | None = None,
              status: str | None = None) -> Page:
    project = get_owned_project(db, user, project_id)
    q = db.query(AnalysisRun).filter(AnalysisRun.project_id == project.id)
    if analysis_type:
        q = q.filter(AnalysisRun.analysis_type == analysis_type)
    if status:
        q = q.filter(AnalysisRun.status == status)
    total = q.count()
    runs = q.order_by(AnalysisRun.created_at.desc()).offset((page - 1) * size).limit(size).all()
    return Page(items=[run_out(r) for r in runs], total=total, page=page, size=size)


def _owned_run(db: Any, user: User, run_id: str) -> AnalysisRun:
    run = db.get(AnalysisRun, run_id)
    if run is None or run.project.owner_id != user.id:
        raise HTTPException(404, "Analyse introuvable.")
    return run


@router.get("/analysis/{run_id}", response_model=RunOut)
def get_run(run_id: str, user: CurrentUser, db: DbSession) -> RunOut:
    return run_out(_owned_run(db, user, run_id))


@router.post("/analysis/{run_id}/cancel", response_model=RunOut)
def cancel_run(run_id: str, user: CurrentUser, db: DbSession) -> RunOut:
    run = runner.request_cancel(db, _owned_run(db, user, run_id))
    audit(db, user, "analysis.cancel", "analysis_run", run.id)
    db.commit()
    return run_out(run)


@router.get("/analysis/{run_id}/events")
async def run_events(run_id: str, user: CurrentUser, db: DbSession) -> StreamingResponse:
    """Progression en Server-Sent Events jusqu'à l'état final."""
    _owned_run(db, user, run_id)

    async def stream() -> AsyncIterator[str]:
        last = None
        for _ in range(1200):
            s = session_factory()()
            try:
                run = s.get(AnalysisRun, run_id)
                payload = {"status": run.status, "progress": run.progress, "steps": run.steps[-1:],
                           "error": run.error_message} if run else {"status": "missing"}
            finally:
                s.close()
            if payload != last:
                yield f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
                last = payload
            if payload["status"] in {"succeeded", "failed", "cancelled", "missing"}:
                return
            await asyncio.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
