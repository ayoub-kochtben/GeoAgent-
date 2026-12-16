from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.models import AnalysisRun, Project, Report
from app.services import storage
from app.services.analysis import summaries
from app.services.reports.pdf import build_report

logger = logging.getLogger("geoagent.reports")


def create_report(db: Session, project: Project, run: AnalysisRun | None, question: str = "",
                  title: str | None = None) -> Report:
    report = Report(project_id=project.id, analysis_run_id=run.id if run else None,
                    title=title or (summaries.run_title(run) if run else f"Synthèse — {project.name}"),
                    question=question[:2000], status="running")
    db.add(report)
    db.flush()
    key = storage.new_key("reports", project.id, "pdf")
    try:
        build_report(db, report, project, run, storage.prepare(key))
        report.storage_key, report.status = key, "succeeded"
    except Exception as exc:
        logger.exception("Échec de génération du rapport %s", report.id)
        report.status, report.error_message = "failed", f"Génération impossible ({type(exc).__name__})."
    db.commit()
    return report
