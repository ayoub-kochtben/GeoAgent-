"""Génération du rapport PDF (ReportLab) à partir d'un run d'analyse validé."""

from __future__ import annotations

import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import matplotlib
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.orm import Session

from app.models import AnalysisRun, DataLayer, Project, Report
from app.services.analysis import summaries
from app.services.geospatial.flood import DISCLAIMER
from app.services.geospatial.vector import area_perimeter
from app.services.reports.render import map_figure

REPORT_VERSION = "1.0.0"
_FONT = "DejaVu"
_FONT_BOLD = "DejaVu-Bold"


def _register_fonts() -> None:
    if _FONT in pdfmetrics.getRegisteredFontNames():
        return
    ttf = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    pdfmetrics.registerFont(TTFont(_FONT, str(ttf / "DejaVuSans.ttf")))
    pdfmetrics.registerFont(TTFont(_FONT_BOLD, str(ttf / "DejaVuSans-Bold.ttf")))


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    navy = colors.HexColor("#0b3d62")
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName=_FONT_BOLD, fontSize=20, textColor=navy,
                                alignment=TA_LEFT, spaceAfter=6),
        "h1": ParagraphStyle("h1", parent=base["Heading2"], fontName=_FONT_BOLD, fontSize=13, textColor=navy,
                             spaceBefore=12, spaceAfter=6),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontName=_FONT, fontSize=9.5, leading=13.5),
        "small": ParagraphStyle("s", parent=base["BodyText"], fontName=_FONT, fontSize=8, leading=11,
                                textColor=colors.HexColor("#555555")),
        "warn": ParagraphStyle("w", parent=base["BodyText"], fontName=_FONT_BOLD, fontSize=9, leading=12.5,
                               textColor=colors.HexColor("#8a1c1c"), backColor=colors.HexColor("#fdecea"),
                               borderPadding=6, spaceBefore=6, spaceAfter=6),
    }


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def _table(rows: list[list[Any]], st: dict[str, ParagraphStyle], widths: list[float] | None = None) -> Table:
    data = [[_p(c, st["small"]) for c in row] for row in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e3eef7")),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#b0bec5")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    return t


def _flatten_params(db: Session, params: dict[str, Any]) -> list[list[str]]:
    rows = []
    for k, v in params.items():
        if v is None:
            continue
        if k.endswith("layer_id") or k in {"layer_a_id", "layer_b_id"}:
            layer = db.get(DataLayer, v)
            v = f"{layer.name} ({v[:8]})" if layer else v
        rows.append([k, str(v)])
    return rows


def _indicator_rows(run: AnalysisRun) -> list[list[Any]]:
    r = run.result or {}
    classes = r.get("class_areas") or r.get("classes")
    if classes:
        return [["Classe", "Surface (km²)", "Part", "Pixels"]] + [
            [c["label"], summaries.fmt(c["area_km2"], "", 3), f"{c['share']:.1%}", summaries.fmt(c["pixels"])]
            for c in classes
        ]
    keys = [(k, v) for k, v in r.items() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    return [["Indicateur", "Valeur"]] + [[k, summaries.fmt(v, "", 3)] for k, v in keys[:20]]


def build_report(db: Session, report: Report, project: Project, run: AnalysisRun | None, out_path: Path) -> Path:
    _register_fonts()
    st = _styles()
    story: list[Any] = []
    now = datetime.now(UTC)
    zone = project.study_area_geometry
    title = report.title or (summaries.run_title(run) if run else f"Rapport — {project.name}")

    story.append(_p("GeoAgent AI — Rapport d'analyse géospatiale", st["small"]))
    story.append(_p(title, st["title"]))
    meta_rows = [["Projet", f"{project.name} ({project.id})"], ["Rapport", report.id],
                 ["Généré le", now.strftime("%Y-%m-%d %H:%M UTC")], ["Version du rapport", REPORT_VERSION]]
    if project.is_demo:
        meta_rows.append(["Données", "PROJET DE DÉMONSTRATION — données synthétiques, ne décrivent pas le terrain réel"])
    if zone is not None:
        ap = area_perimeter(zone) if zone.geom_type in ("Polygon", "MultiPolygon") else None
        b = zone.bounds
        meta_rows.append(["Zone analysée", f"Emprise {b[0]:.4f}, {b[1]:.4f} → {b[2]:.4f}, {b[3]:.4f} (EPSG:4326)"
                          + (f" — {summaries.fmt(ap['area_km2'], 'km²', 2)}" if ap else "")])
    if run:
        dates = sorted({s.get("date") for s in run.result.get("sources", []) if s.get("date")})
        meta_rows.append(["Période / dates des données", ", ".join(dates) if dates else "non renseignée"])
        meta_rows.append(["Analyse", f"{summaries.run_title(run)} — run {run.id}"])
    story.append(_table([["Champ", "Valeur"], *meta_rows], st, [4.2 * cm, 12.3 * cm]))

    if report.question:
        story.append(_p("Question de départ", st["h1"]))
        story.append(_p(report.question, st["body"]))

    story.append(_p("Résumé exécutif", st["h1"]))
    if run is None:
        story.append(_p("Aucune analyse associée : rapport de synthèse du projet.", st["body"]))
    else:
        for f in summaries.facts(run):
            story.append(_p(f"• {f}", st["body"]))
        if run.analysis_type == "flood-susceptibility":
            story.append(_p(DISCLAIMER, st["warn"]))

    # Sources
    story.append(_p("Sources de données", st["h1"]))
    sources = (run.result or {}).get("sources", []) if run else []
    if not sources:
        layers = db.query(DataLayer).filter(DataLayer.project_id == project.id).all()
        sources = [{"name": l.name, "type": l.layer_type, "origin": (l.source_metadata or {}).get("origin", l.source_type),
                    "date": l.created_at.date().isoformat(), "crs": l.crs,
                    "synthetic": bool((l.source_metadata or {}).get("synthetic"))} for l in layers]
    if sources:
        story.append(_table([["Couche", "Type", "Origine", "Date", "CRS", "Synthétique"]] + [
            [s.get("name"), s.get("type"), s.get("origin"), s.get("date"), s.get("crs"),
             "oui" if s.get("synthetic") else "non"] for s in sources], st,
            [4.2 * cm, 1.6 * cm, 4.4 * cm, 2.2 * cm, 2.3 * cm, 1.8 * cm]))
    else:
        story.append(_p("Aucune couche.", st["body"]))

    if run:
        story.append(_p("Méthode et paramètres", st["h1"]))
        r = run.result or {}
        method = r.get("method") or r.get("formula") or summaries.run_title(run)
        story.append(_p(f"Méthode : {method}. Version d'algorithme : {run.algorithm_version}. "
                        f"Exécuté du {run.started_at:%Y-%m-%d %H:%M:%S} au {run.completed_at:%H:%M:%S} UTC."
                        if run.started_at and run.completed_at else f"Méthode : {method}.", st["body"]))
        if r.get("metric_crs"):
            story.append(_p(f"Mesures en CRS projeté {r['metric_crs']}"
                            + (f", résolution {r['resolution_m'][0]:.1f} m." if r.get("resolution_m") else "."),
                            st["body"]))
        params = _flatten_params(db, run.parameters)
        if r.get("weights_effective"):
            params.append(["pondérations effectives", str(r["weights_effective"])])
            params.append(["statut des pondérations", r.get("weights_status", "")])
        story.append(_table([["Paramètre", "Valeur"], *params], st, [5 * cm, 11.5 * cm]))

        # Carte
        out_ids: list[str] = run.output_layer_ids or []
        outs = [db.get(DataLayer, i) for i in out_ids]
        outs = [o for o in outs if o is not None]
        raster_out = next((o for o in outs if o.layer_type == "raster" and (o.source_metadata or {}).get("class_labels")),
                          next((o for o in outs if o.layer_type == "raster"), None))
        vec_outs = [o for o in outs if o.layer_type == "vector"]
        if not vec_outs:
            vec_outs = [l for l in (db.get(DataLayer, i) for i in run.input_layer_ids)
                        if l is not None and l.layer_type == "vector"][:2]
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "map.png"
            try:
                map_figure(zone, raster_out, vec_outs, title, img)
                story.append(_p("Carte", st["h1"]))
                story.append(Image(str(img), width=16 * cm, height=12.4 * cm))
                story.append(_p("Fond de carte non inclus (rendu hors ligne). Coordonnées en degrés WGS84.",
                                st["small"]))
            except Exception as exc:  # carte facultative : le rapport reste utile sans
                story.append(_p(f"Carte non générée ({type(exc).__name__}).", st["small"]))
            story.append(_p("Indicateurs", st["h1"]))
            story.append(_table(_indicator_rows(run), st))
            if r.get("factor_means_by_class"):
                rows = r["factor_means_by_class"]
                keys = [k for k in rows[0] if k != "class"]
                story.append(Spacer(1, 6))
                story.append(_p("Valeurs moyennes des facteurs par classe", st["body"]))
                story.append(_table([["Classe", *keys]] + [[row["class"], *[row[k] for k in keys]] for row in rows], st))

            story.append(_p("Résultats et interprétation", st["h1"]))
            interp = r.get("interpretation_note") or (
                "Les classes reflètent une combinaison relative de facteurs topographiques et hydrographiques "
                "dans la zone ; elles ne prédisent pas d'événement." if run.analysis_type == "flood-susceptibility"
                else "Les valeurs ci-dessus sont calculées de façon déterministe à partir des couches citées.")
            story.append(_p(interp, st["body"]))

            story.append(_p("Limites, incertitudes et recommandations", st["h1"]))
            limits = list(r.get("limitations", [])) + list(run.warnings or [])
            if any(s.get("synthetic") for s in sources):
                limits.append("Données synthétiques de démonstration : résultats non représentatifs du terrain réel.")
            for lim in limits or ["Aucune limite spécifique signalée par le traitement."]:
                story.append(_p(f"• {lim}", st["body"]))
            story.append(Spacer(1, 4))
            for rec in summaries.recommendations(run):
                story.append(_p(f"→ {rec}", st["body"]))

            story.append(Spacer(1, 10))
            story.append(_p(f"Généré par GeoAgent AI le {now:%Y-%m-%d %H:%M UTC} — rapport v{REPORT_VERSION}, "
                            f"algorithme {run.analysis_type} v{run.algorithm_version}. Les calculs sont effectués "
                            "par du code déterministe ; le texte ne contient aucun chiffre non calculé.", st["small"]))
            out_path.parent.mkdir(parents=True, exist_ok=True)
            doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                                    topMargin=1.6 * cm, bottomMargin=1.6 * cm, title=title, author="GeoAgent AI")
            doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
            return out_path

    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=1.6 * cm, bottomMargin=1.6 * cm, title=title, author="GeoAgent AI")
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return out_path


def _footer(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    canvas.setFont(_FONT, 7)
    canvas.setFillColor(colors.HexColor("#78909c"))
    canvas.drawString(2 * cm, 1 * cm, "GeoAgent AI — résultats indicatifs, à valider par des spécialistes")
    canvas.drawRightString(A4[0] - 2 * cm, 1 * cm, f"Page {doc.page}")
    canvas.restoreState()


__all__ = ["build_report", "PageBreak"]
