"""Santé, tableau de bord, démo, géocodage et administration."""

from __future__ import annotations

import re
from typing import Any

import httpx
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import func, text

from app.agents.llm import OpenAICompatibleProvider, get_llm
from app.api.serializers import project_out, run_out
from app.core.config import get_settings
from app.core.db import get_engine
from app.core.security import AdminUser, CurrentUser, DbSession, audit
from app.models import (
    AgentConversation,
    AnalysisRun,
    AuditLog,
    DataLayer,
    Project,
    Report,
    User,
)
from app.schemas.api import AdminUserPatch, ProjectOut, UserOut
from app.services.demo import create_demo_project
from app.services.geospatial.vector import GeoToolError

router = APIRouter(tags=["system"])


def _db_status() -> dict[str, Any]:
    try:
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
            postgis = None
            if conn.dialect.name == "postgresql":
                postgis = conn.execute(text("SELECT postgis_lib_version()")).scalar()
        return {"ok": True, "dialect": get_engine().dialect.name, "postgis": postgis}
    except Exception as exc:  # pragma: no cover
        return {"ok": False, "error": type(exc).__name__}


def _llm_status() -> dict[str, Any]:
    llm = get_llm()
    if llm is None:
        return {"ok": True, "provider": "none", "mode": "règles (sans LLM)"}
    reachable = llm.ping() if isinstance(llm, OpenAICompatibleProvider) else True
    planning = get_settings().llm_planning_mode
    mode = ("LLM + règles" if planning == "fallback" else "LLM") if reachable else "règles (LLM injoignable)"
    return {"ok": reachable, "provider": llm.name, "model": llm.model, "planning_mode": planning, "mode": mode}


@router.get("/health")
def health() -> dict[str, Any]:
    db = _db_status()
    return {"status": "ok" if db["ok"] else "degraded", "database": db, "version": "1.0.0"}


@router.get("/dashboard")
def dashboard(user: CurrentUser, db: DbSession) -> dict[str, Any]:
    pids = [p for (p,) in db.query(Project.id).filter(Project.owner_id == user.id).all()]
    runs_q = db.query(AnalysisRun).filter(AnalysisRun.project_id.in_(pids)) if pids else None
    recent_runs = runs_q.order_by(AnalysisRun.created_at.desc()).limit(8).all() if runs_q is not None else []
    active = runs_q.filter(AnalysisRun.status.in_(["queued", "running"])).all() if runs_q is not None else []
    by_status: dict[str, int] = {}
    if pids:
        for status, n in (db.query(AnalysisRun.status, func.count(AnalysisRun.id))
                          .filter(AnalysisRun.project_id.in_(pids)).group_by(AnalysisRun.status)):
            by_status[status] = n
    projects = (db.query(Project).filter(Project.owner_id == user.id).order_by(Project.updated_at.desc())
                .limit(5).all())
    alerts = []
    if not pids:
        alerts.append({"level": "info", "message": "Aucun projet : créez-en un ou chargez le projet de démonstration."})
    for p in projects:
        if p.study_area_geometry is None:
            alerts.append({"level": "warning", "message": f"« {p.name} » n'a pas de zone d'étude."})
        if not db.query(DataLayer.id).filter(DataLayer.project_id == p.id).first():
            alerts.append({"level": "warning", "message": f"« {p.name} » ne contient aucune couche."})
    llm = _llm_status()
    if not llm["ok"]:
        alerts.append({"level": "warning", "message": "LLM injoignable : l'assistant fonctionne en mode règles."})
    return {
        "counts": {
            "projects": len(pids),
            "layers": db.query(func.count(DataLayer.id)).filter(DataLayer.project_id.in_(pids)).scalar() if pids else 0,
            "analyses": sum(by_status.values()),
            "reports": db.query(func.count(Report.id)).filter(Report.project_id.in_(pids)).scalar() if pids else 0,
            "conversations": (db.query(func.count(AgentConversation.id))
                              .filter(AgentConversation.user_id == user.id).scalar() or 0),
        },
        "analyses_by_status": by_status,
        "recent_runs": [run_out(r).model_dump(mode="json", include={"id", "project_id", "title", "status",
                                                                   "progress", "created_at", "analysis_type"})
                        for r in recent_runs],
        "active_runs": [run_out(r).model_dump(mode="json", include={"id", "project_id", "title", "status", "progress"})
                        for r in active],
        "recent_projects": [project_out(db, p).model_dump(mode="json") for p in projects],
        "alerts": alerts,
        "services": {"llm": llm, "satellite": {"enabled": get_settings().satellite_enabled}},
    }


@router.post("/demo/project", response_model=ProjectOut, status_code=201)
def demo_project(user: CurrentUser, db: DbSession) -> ProjectOut:
    try:
        project = create_demo_project(db, user)
    except GeoToolError as exc:
        raise HTTPException(503, str(exc)) from exc
    audit(db, user, "project.demo", "project", project.id)
    db.commit()
    return project_out(db, project)


_COORD = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)\s*$")


@router.get("/geocode")
def geocode(user: CurrentUser, q: str = Query(min_length=2, max_length=200)) -> dict[str, Any]:
    """Coordonnées « lat, lon » analysées localement ; sinon Nominatim (OSM) côté serveur."""
    m = _COORD.match(q)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            return {"results": [{"label": f"{lat:.5f}, {lon:.5f}", "lat": lat, "lon": lon, "bbox": None}]}
        raise HTTPException(422, "Coordonnées hors limites.")
    s = get_settings()
    if not s.geocoder_enabled:
        return {"results": [], "message": "Géocodage désactivé : saisissez des coordonnées « lat, lon »."}
    try:
        resp = httpx.get(s.geocoder_url, params={"q": q, "format": "jsonv2", "limit": 5},
                         headers={"User-Agent": "GeoAgent-AI/1.0 (open-source demo)"}, timeout=s.external_timeout_s)
        resp.raise_for_status()
        items = resp.json()
    except httpx.HTTPError:
        return {"results": [], "message": "Service de géocodage indisponible : saisissez des coordonnées."}
    return {"results": [{"label": i.get("display_name"), "lat": float(i["lat"]), "lon": float(i["lon"]),
                         "bbox": [float(v) for v in i.get("boundingbox", [])] or None} for i in items],
            "attribution": "© OpenStreetMap contributors (Nominatim)"}


# ------------------------------------------------------------------------ administration
@router.get("/admin/users", response_model=list[UserOut])
def admin_users(_: AdminUser, db: DbSession) -> list[UserOut]:
    return [UserOut.model_validate(u) for u in db.query(User).order_by(User.created_at.desc()).limit(500)]


@router.patch("/admin/users/{user_id}", response_model=UserOut)
def admin_patch_user(user_id: str, body: AdminUserPatch, admin: AdminUser, db: DbSession) -> UserOut:
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(404, "Utilisateur introuvable.")
    if target.id == admin.id and (body.role == "user" or body.is_active is False):
        raise HTTPException(409, "Un administrateur ne peut pas se rétrograder ou se désactiver lui-même.")
    if body.role:
        target.role = body.role
    if body.is_active is not None:
        target.is_active = body.is_active
    audit(db, admin, "admin.user_update", "user", target.id, **body.model_dump(exclude_none=True))
    db.commit()
    return UserOut.model_validate(target)


@router.get("/admin/status")
def admin_status(_: AdminUser, db: DbSession) -> dict[str, Any]:
    s = get_settings()
    return {
        "database": _db_status(), "llm": _llm_status(),
        "jobs": {k: v for k, v in db.query(AnalysisRun.status, func.count(AnalysisRun.id)).group_by(AnalysisRun.status)},
        "limits": {"max_upload_mb": s.max_upload_mb, "max_features": s.max_features,
                   "max_raster_pixels": s.max_raster_pixels, "analysis_timeout_s": s.analysis_timeout_s,
                   "max_concurrent_jobs": s.max_concurrent_jobs, "agent_max_steps": s.agent_max_steps},
        "sources": {"stac": s.stac_search_url if s.satellite_enabled else None,
                    "geocoder": s.geocoder_url if s.geocoder_enabled else None},
        "users": db.query(func.count(User.id)).scalar(),
    }


@router.get("/admin/audit")
def admin_audit(_: AdminUser, db: DbSession, limit: int = Query(100, ge=1, le=500)) -> list[dict[str, Any]]:
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit).all()
    return [{"id": l.id, "user_id": l.user_id, "action": l.action, "target_type": l.target_type,
             "target_id": l.target_id, "details": l.details, "created_at": l.created_at.isoformat()} for l in logs]
