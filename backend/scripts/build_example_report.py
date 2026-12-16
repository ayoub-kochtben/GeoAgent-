"""Produit docs/exemple-rapport-inondation.pdf à partir du projet de démonstration (base temporaire)."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix="geoagent-example-"))
os.environ.update({"DATABASE_URL": f"sqlite:///{(tmp / 'ex.db').as_posix()}", "DATA_DIR": str(tmp / "data"),
                   "JWT_SECRET": "example-only-secret-0123456789abcdef", "JOBS_SYNC": "true", "LLM_PROVIDER": "none"})

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "docs" / "exemple-rapport-inondation.pdf"

with TestClient(app) as c:
    tok = c.post("/api/v1/auth/register", json={"email": "example@geoagent-demo.com", "password": "Example123"}).json()
    h = {"Authorization": f"Bearer {tok['access_token']}"}
    pid = c.post("/api/v1/demo/project", headers=h).json()["id"]
    layers = c.get(f"/api/v1/projects/{pid}/layers", headers=h).json()
    dem = next(l["id"] for l in layers if l["role"] == "dem")
    water = next(l["id"] for l in layers if l["role"] == "water")
    run = c.post(f"/api/v1/projects/{pid}/analysis/flood-susceptibility",
                 json={"dem_layer_id": dem, "water_layer_id": water}, headers=h).json()
    rep = c.post(f"/api/v1/projects/{pid}/reports", headers=h, json={
        "analysis_run_id": run["id"],
        "question": "Analyse la zone autour de Sfax : identifie les secteurs présentant une susceptibilité élevée "
                    "aux inondations et explique les facteurs."}).json()
    pdf = c.get(f"/api/v1/reports/{rep['id']}/download", headers=h)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(pdf.content)
    print(f"{OUT} ({len(pdf.content) // 1024} Ko)")
shutil.rmtree(tmp, ignore_errors=True)
