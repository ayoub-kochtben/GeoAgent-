"""Point d'entrée FastAPI de GeoAgent AI."""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    analysis,
    assistant,
    auth,
    layers,
    projects,
    reports,
    satellite,
    system,
)
from app.core.config import get_settings
from app.core.migrate import bootstrap_admin, upgrade_database


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {"ts": self.formatTime(record), "level": record.levelname, "logger": record.name,
                   "msg": record.getMessage()}
        for key in ("request_id", "path", "status", "duration_ms"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger("geoagent")
    root.handlers = [handler]
    root.setLevel(logging.INFO)
    root.propagate = False


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    settings = get_settings()
    settings.effective_jwt_secret()  # échoue en production si absent
    for d in (settings.uploads_dir, settings.outputs_dir, settings.reports_dir):
        d.mkdir(parents=True, exist_ok=True)
    upgrade_database()
    bootstrap_admin()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="GeoAgent AI API", version="1.0.0", lifespan=lifespan,
                  docs_url=f"{settings.api_prefix}/docs", openapi_url=f"{settings.api_prefix}/openapi.json",
                  description="Plateforme d'analyse géospatiale multi-agents. Résultats indicatifs.")
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type"],
                       expose_headers=["X-Bounds", "X-Legend", "X-Request-ID"])
    log = logging.getLogger("geoagent.http")

    @app.middleware("http")
    async def request_log(request: Request, call_next):  # type: ignore[no-untyped-def]
        rid = uuid.uuid4().hex[:12]
        start = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        log.info("request", extra={"request_id": rid, "path": f"{request.method} {request.url.path}",
                                   "status": response.status_code,
                                   "duration_ms": round((time.perf_counter() - start) * 1000, 1)})
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"field": ".".join(str(p) for p in e.get("loc", [])[1:]), "message": e.get("msg")}
                  for e in exc.errors()]
        return JSONResponse({"detail": errors[0]["message"] if errors else "Requête invalide.", "errors": errors},
                            status_code=422)

    @app.get("/", include_in_schema=False)
    def root() -> dict[str, str]:
        return {"name": "GeoAgent AI API", "docs": f"{settings.api_prefix}/docs",
                "health": f"{settings.api_prefix}/health"}

    for r in (auth, projects, layers, analysis, assistant, reports, satellite, system):
        app.include_router(r.router, prefix=settings.api_prefix)
    return app


app = create_app()
