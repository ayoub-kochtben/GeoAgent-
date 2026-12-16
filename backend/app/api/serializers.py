from __future__ import annotations

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import AnalysisRun, DataLayer, Project
from app.schemas.api import LayerOut, ProjectOut, RunOut, geom_to_geojson
from app.services.analysis import summaries
from app.services.geospatial.vector import area_perimeter


def project_out(db: Session, p: Project) -> ProjectOut:
    km2 = None
    if p.study_area_geometry is not None:
        try:
            km2 = area_perimeter(p.study_area_geometry)["area_km2"]
        except Exception:
            km2 = None
    return ProjectOut(
        id=p.id, name=p.name, description=p.description, crs=p.crs, is_demo=p.is_demo,
        study_area=geom_to_geojson(p.study_area_geometry), study_area_km2=km2,
        layer_count=db.query(func.count(DataLayer.id)).filter(DataLayer.project_id == p.id).scalar() or 0,
        run_count=db.query(func.count(AnalysisRun.id)).filter(AnalysisRun.project_id == p.id).scalar() or 0,
        created_at=p.created_at, updated_at=p.updated_at,
    )


def layer_out(l: DataLayer) -> LayerOut:
    return LayerOut(id=l.id, project_id=l.project_id, name=l.name, layer_type=l.layer_type,
                    source_type=l.source_type, role=l.role, crs=l.crs,
                    bounds=list(l.bounds.bounds) if l.bounds is not None else None,
                    feature_count=l.feature_count, source_metadata=l.source_metadata or {},
                    created_at=l.created_at)


def run_out(r: AnalysisRun) -> RunOut:
    out = RunOut.model_validate(r)
    out.title = summaries.run_title(r)
    out.facts = summaries.facts(r) if r.status == "succeeded" else []
    return out
