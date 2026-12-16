from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse

from app.core.security import CurrentUser, DbSession, audit, get_owned_project
from app.models import AnalysisRun, Project, Report
from app.schemas.api import Page, ReportIn, ReportOut
from app.services import storage
from app.services.reports.service import create_report

router = APIRouter(tags=["reports"])


@router.post("/projects/{project_id}/reports", response_model=ReportOut, status_code=201)
def new_report(project_id: str, body: ReportIn, user: CurrentUser, db: DbSession) -> ReportOut:
    project = get_owned_project(db, user, project_id)
    run = None
    if body.analysis_run_id:
        run = db.get(AnalysisRun, body.analysis_run_id)
        if run is None or run.project_id != project.id:
            raise HTTPException(404, "Analyse introuvable.")
        if run.status != "succeeded":
            raise HTTPException(409, "Seule une analyse terminée avec succès peut faire l'objet d'un rapport.")
    report = create_report(db, project, run, body.question, body.title)
    audit(db, user, "report.create", "report", report.id, project_id=project.id)
    db.commit()
    return ReportOut.model_validate(report)


@router.get("/reports", response_model=Page)
def list_reports(user: CurrentUser, db: DbSession, project_id: str | None = None, page: int = Query(1, ge=1),
                 size: int = Query(20, ge=1, le=100)) -> Page:
    q = db.query(Report).join(Project).filter(Project.owner_id == user.id)
    if project_id:
        q = q.filter(Report.project_id == project_id)
    total = q.count()
    items = q.order_by(Report.created_at.desc()).offset((page - 1) * size).limit(size).all()
    return Page(items=[ReportOut.model_validate(r) for r in items], total=total, page=page, size=size)


def _owned(db: DbSession, user: CurrentUser, report_id: str) -> Report:
    report = db.get(Report, report_id)
    if report is None or report.project.owner_id != user.id:
        raise HTTPException(404, "Rapport introuvable.")
    return report


@router.get("/reports/{report_id}", response_model=ReportOut)
def get_report(report_id: str, user: CurrentUser, db: DbSession) -> ReportOut:
    return ReportOut.model_validate(_owned(db, user, report_id))


@router.get("/reports/{report_id}/download")
def download_report(report_id: str, user: CurrentUser, db: DbSession) -> FileResponse:
    report = _owned(db, user, report_id)
    if report.status != "succeeded" or not report.storage_key:
        raise HTTPException(409, "Rapport non disponible.")
    path = storage.resolve(report.storage_key)
    if not path.exists():
        raise HTTPException(404, "Fichier du rapport introuvable.")
    return FileResponse(path, media_type="application/pdf", filename=f"geoagent-rapport-{report.id[:8]}.pdf")
