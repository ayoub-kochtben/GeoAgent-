"""Exécution suivie des analyses : statut, étapes, progression, timeout, annulation.

Les traitements tournent dans un pool de threads borné (`MAX_CONCURRENT_JOBS`) ;
chaque job ouvre sa propre session. L'annulation est coopérative : elle est
vérifiée à chaque étape de progression. En multi-instance, remplacer le pool par
une file (Redis/RQ, Celery) — l'interface `submit()` reste la même.
"""

from __future__ import annotations

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import session_factory
from app.models import AnalysisRun, Project, User, utcnow
from app.schemas.analysis import PARAMS_BY_TYPE
from app.services.analysis.executors import ALGO_VERSIONS, EXECUTORS, ExecContext
from app.services.geospatial.vector import GeoToolError

logger = logging.getLogger("geoagent.jobs")
_pool: ThreadPoolExecutor | None = None
_pool_lock = threading.Lock()


class JobCancelled(Exception):
    pass


class JobTimeout(Exception):
    pass


def _get_pool() -> ThreadPoolExecutor:
    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = ThreadPoolExecutor(max_workers=get_settings().max_concurrent_jobs,
                                       thread_name_prefix="geoagent-job")
        return _pool


def validate_params(analysis_type: str, params: dict[str, Any]) -> BaseModel:
    schema = PARAMS_BY_TYPE.get(analysis_type)
    if schema is None:
        raise GeoToolError(f"Type d'analyse inconnu : {analysis_type}")
    return schema.model_validate(params)


def create_run(db: Session, project: Project, user: User, analysis_type: str, params: dict[str, Any]) -> AnalysisRun:
    model = validate_params(analysis_type, params)
    run = AnalysisRun(project_id=project.id, user_id=user.id, analysis_type=analysis_type,
                      algorithm_version=ALGO_VERSIONS[analysis_type], status="queued",
                      parameters=model.model_dump(mode="json"),
                      steps=[{"label": "En file d'attente", "at": utcnow().isoformat()}])
    db.add(run)
    db.commit()
    return run


def execute(run_id: str) -> None:
    """Exécute un run dans une session dédiée (thread de travail ou appel synchrone)."""
    settings = get_settings()
    db = session_factory()()
    started = time.monotonic()
    try:
        run = db.get(AnalysisRun, run_id)
        if run is None:
            return
        if run.cancel_requested or run.status == "cancelled":
            run.status = "cancelled"
            run.completed_at = utcnow()
            db.commit()
            return
        run.status, run.started_at, run.progress = "running", utcnow(), 0.02
        run.steps = [*run.steps, {"label": "Démarrage", "at": utcnow().isoformat()}]
        db.commit()

        def progress(label: str, value: float) -> None:
            db.refresh(run, attribute_names=["cancel_requested"])
            if run.cancel_requested:
                raise JobCancelled()
            if time.monotonic() - started > settings.analysis_timeout_s:
                raise JobTimeout()
            run.progress = round(min(max(value, 0.0), 0.99), 3)
            run.steps = [*run.steps, {"label": label, "at": utcnow().isoformat(), "progress": run.progress}]
            db.commit()

        project = db.get(Project, run.project_id)
        assert project is not None
        ctx = ExecContext(db=db, project=project, progress=progress)
        params = validate_params(run.analysis_type, run.parameters)
        result = EXECUTORS[run.analysis_type](ctx, params)
        db.refresh(run, attribute_names=["cancel_requested"])
        if run.cancel_requested:
            raise JobCancelled()
        run.result = {**result, "sources": ctx.sources, "algorithm_version": run.algorithm_version,
                      "duration_s": round(time.monotonic() - started, 3)}
        run.warnings = ctx.warnings
        run.input_layer_ids = ctx.input_layer_ids
        run.output_layer_ids = ctx.output_layer_ids
        run.status, run.progress, run.completed_at = "succeeded", 1.0, utcnow()
        run.steps = [*run.steps, {"label": "Terminé", "at": utcnow().isoformat(), "progress": 1.0}]
        db.commit()
        logger.info("run %s (%s) terminé en %.2fs", run.id, run.analysis_type, time.monotonic() - started)
    except JobCancelled:
        db.rollback()
        _finish(db, run_id, "cancelled", "Traitement annulé par l'utilisateur.")
    except JobTimeout:
        db.rollback()
        _finish(db, run_id, "failed", f"Délai maximal dépassé ({settings.analysis_timeout_s} s).")
    except (GeoToolError, ValidationError, ValueError) as exc:
        db.rollback()
        _finish(db, run_id, "failed", str(exc))
    except Exception:
        db.rollback()
        logger.exception("run %s : erreur inattendue", run_id)
        _finish(db, run_id, "failed", "Erreur interne pendant le traitement (voir journaux serveur).")
    finally:
        db.close()


def _finish(db: Session, run_id: str, status: str, message: str) -> None:
    run = db.get(AnalysisRun, run_id)
    if run is None:
        return
    run.status, run.error_message, run.completed_at = status, message, utcnow()
    run.steps = [*run.steps, {"label": "Annulé" if status == "cancelled" else "Échec", "at": utcnow().isoformat()}]
    db.commit()


def submit(run_id: str, sync: bool | None = None) -> None:
    if sync if sync is not None else get_settings().jobs_sync:
        execute(run_id)
    else:
        _get_pool().submit(execute, run_id)


def request_cancel(db: Session, run: AnalysisRun) -> AnalysisRun:
    if run.status in {"succeeded", "failed", "cancelled"}:
        return run
    run.cancel_requested = True
    if run.status == "queued":
        run.status, run.completed_at = "cancelled", utcnow()
    db.commit()
    return run


def run_and_wait(db: Session, project: Project, user: User, analysis_type: str,
                 params: dict[str, Any]) -> AnalysisRun:
    """Utilisé par les agents : crée, exécute de façon synchrone, renvoie le run à jour."""
    run = create_run(db, project, user, analysis_type, params)
    execute(run.id)
    db.expire_all()
    refreshed = db.get(AnalysisRun, run.id)
    assert refreshed is not None
    return refreshed
