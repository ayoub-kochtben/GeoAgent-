"""API : authentification, projets, couches, analyses, rapports, permissions."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient
from shapely.geometry import box

from tests.conftest import register

ZONE = {"type": "Polygon", "coordinates": [[[10.72, 34.70], [10.80, 34.70], [10.80, 34.77], [10.72, 34.77],
                                            [10.72, 34.70]]]}


def test_health(client: TestClient) -> None:
    body = client.get("/api/v1/health").json()
    assert body["status"] == "ok" and body["database"]["ok"]


def test_register_login_me(client: TestClient) -> None:
    r = client.post("/api/v1/auth/register", json={"email": "Alice@Example.com", "password": "Secret123"})
    assert r.status_code == 201
    assert client.post("/api/v1/auth/register", json={"email": "alice@example.com",
                                                      "password": "Secret123"}).status_code == 409
    assert client.post("/api/v1/auth/login", json={"email": "alice@example.com",
                                                   "password": "wrong-pass1"}).status_code == 401
    login = client.post("/api/v1/auth/login", json={"email": "alice@example.com", "password": "Secret123"})
    assert login.status_code == 200 and login.json()["expires_in"] > 0
    h = {"Authorization": f"Bearer {login.json()['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=h).json()
    assert me["email"] == "alice@example.com" and me["role"] == "user"
    assert "password_hash" not in me
    assert client.post("/api/v1/auth/refresh", headers=h).status_code == 200


def test_weak_password_and_missing_token(client: TestClient) -> None:
    assert client.post("/api/v1/auth/register", json={"email": "b@example.com", "password": "short"}).status_code == 422
    assert client.post("/api/v1/auth/register", json={"email": "b@example.com",
                                                      "password": "onlyletters"}).status_code == 422
    assert client.get("/api/v1/projects").status_code == 401
    assert client.get("/api/v1/projects", headers={"Authorization": "Bearer forged.token.value"}).status_code == 401


def test_project_crud_and_area(client: TestClient, auth: dict) -> None:
    r = client.post("/api/v1/projects", json={"name": "Sfax nord", "study_area": ZONE}, headers=auth)
    assert r.status_code == 201
    p = r.json()
    assert 50 < p["study_area_km2"] < 70
    listing = client.get("/api/v1/projects?size=5", headers=auth).json()
    assert listing["total"] >= 1 and listing["items"][0]["id"] == p["id"]
    patched = client.patch(f"/api/v1/projects/{p['id']}", json={"name": "Renommé"}, headers=auth).json()
    assert patched["name"] == "Renommé"
    export = client.get(f"/api/v1/projects/{p['id']}/study-area.geojson", headers=auth)
    assert export.json()["type"] == "FeatureCollection"
    bad = client.post("/api/v1/projects", json={"name": "x", "study_area": {"type": "Point",
                                                                           "coordinates": [10, 34]}}, headers=auth)
    assert bad.status_code == 422
    assert client.delete(f"/api/v1/projects/{p['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/v1/projects/{p['id']}", headers=auth).status_code == 404


def test_upload_preview_then_import_and_analyses(client: TestClient, auth: dict) -> None:
    p = client.post("/api/v1/projects", json={"name": "Import", "study_area": ZONE}, headers=auth).json()
    gj = json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": box(10.75, 34.72, 10.76, 34.73).__geo_interface__, "properties": {"n": 1}},
        {"type": "Feature", "geometry": box(10.90, 34.90, 10.91, 34.91).__geo_interface__, "properties": {"n": 2}},
    ]})
    files = {"file": ("batiments.geojson", gj, "application/geo+json")}
    prev = client.post(f"/api/v1/projects/{p['id']}/layers/preview", files=files, headers=auth)
    assert prev.status_code == 200 and prev.json()["feature_count"] == 2
    assert prev.json()["suggested_role"] == "buildings"
    assert client.get(f"/api/v1/projects/{p['id']}/layers", headers=auth).json() == []  # rien d'enregistré
    up = client.post(f"/api/v1/projects/{p['id']}/layers/upload", files=files, data={"role": "buildings"}, headers=auth)
    assert up.status_code == 201
    layer = up.json()
    fc = client.get(f"/api/v1/layers/{layer['id']}/geojson", headers=auth).json()
    assert len(fc["features"]) == 2

    area = client.post(f"/api/v1/projects/{p['id']}/analysis/vector", json={"operation": "area"}, headers=auth).json()
    assert area["status"] == "succeeded" and area["result"]["metric_crs"] == "EPSG:32632"
    count = client.post(f"/api/v1/projects/{p['id']}/analysis/vector",
                        json={"operation": "count", "layer_id": layer["id"]}, headers=auth).json()
    assert count["result"]["count"] == 1 and count["result"]["total_features"] == 2
    buf = client.post(f"/api/v1/projects/{p['id']}/analysis/vector",
                      json={"operation": "buffer", "layer_id": layer["id"], "distance_m": 200}, headers=auth).json()
    assert buf["status"] == "succeeded" and buf["output_layer_ids"]
    clip = client.post(f"/api/v1/projects/{p['id']}/analysis/vector",
                       json={"operation": "clip", "layer_id": layer["id"]}, headers=auth).json()
    assert clip["result"]["feature_count"] == 1
    invalid = client.post(f"/api/v1/projects/{p['id']}/analysis/vector", json={"operation": "buffer",
                                                                              "layer_id": layer["id"]}, headers=auth)
    assert invalid.status_code == 422
    runs = client.get(f"/api/v1/projects/{p['id']}/analysis", headers=auth).json()
    assert runs["total"] == 4
    run = client.get(f"/api/v1/analysis/{area['id']}", headers=auth).json()
    assert run["parameters"] == {"operation": "area", "layer_id": None, "other_layer_id": None, "distance_m": None,
                                 "repair": False}
    assert run["algorithm_version"] and run["completed_at"] and run["facts"]
    gpkg = client.get(f"/api/v1/layers/{buf['output_layer_ids'][0]}/download.gpkg", headers=auth)
    assert gpkg.content[:16] == b"SQLite format 3\x00"


def test_demo_project_full_pipeline_and_report(client: TestClient, demo: dict) -> None:
    h, pid, roles = demo["headers"], demo["project"]["id"], demo["by_role"]
    assert demo["project"]["is_demo"]
    dem = roles["dem"][0]["id"]
    water = roles["water"][0]["id"]
    sats = sorted(roles["satellite"], key=lambda l: l["source_metadata"]["date"])

    terrain = client.post(f"/api/v1/projects/{pid}/analysis/terrain", json={"dem_layer_id": dem,
                                                                          "operation": "classify"}, headers=h).json()
    assert terrain["status"] == "succeeded", terrain["error_message"]
    assert terrain["result"]["resolution_m"] == [30.0, 30.0]

    ndvi = client.post(f"/api/v1/projects/{pid}/analysis/ndvi", json={"layer_id": sats[0]["id"]}, headers=h).json()
    assert ndvi["status"] == "succeeded", ndvi["error_message"]
    assert -0.2 < ndvi["result"]["statistics"]["mean"] < 0.8

    change = client.post(f"/api/v1/projects/{pid}/analysis/change-detection",
                         json={"layer_a_id": sats[0]["id"], "layer_b_id": sats[1]["id"], "threshold": 0.1},
                         headers=h).json()
    assert change["status"] == "succeeded", change["error_message"]
    labels = {c["label"]: c["area_km2"] for c in change["result"]["classes"]}
    assert labels["Diminution potentielle"] > 0 and labels["Augmentation potentielle"] > 0

    fl = client.post(f"/api/v1/projects/{pid}/analysis/flood-susceptibility",
                     json={"dem_layer_id": dem, "water_layer_id": water}, headers=h).json()
    assert fl["status"] == "succeeded", fl["error_message"]
    assert fl["result"]["factors_used"] == ["elevation", "slope", "distance_to_water"]
    assert "ne constitue pas une prévision" in fl["result"]["disclaimer"]
    assert any(s["synthetic"] for s in fl["result"]["sources"])

    png = client.get(f"/api/v1/layers/{fl['output_layer_ids'][0]}/preview.png", headers=h)
    assert png.status_code == 200 and png.content[:4] == b"\x89PNG" and json.loads(png.headers["X-Bounds"])

    rep = client.post(f"/api/v1/projects/{pid}/reports", json={"analysis_run_id": fl["id"],
                                                               "question": "Zones inondables ?"}, headers=h)
    assert rep.status_code == 201 and rep.json()["status"] == "succeeded", rep.json()
    pdf = client.get(f"/api/v1/reports/{rep.json()['id']}/download", headers=h)
    assert pdf.status_code == 200 and pdf.content[:5] == b"%PDF-" and len(pdf.content) > 20_000

    dash = client.get("/api/v1/dashboard", headers=h).json()
    assert dash["counts"]["analyses"] >= 4 and dash["counts"]["reports"] >= 1


def test_flood_refused_without_dem(client: TestClient, demo: dict) -> None:
    h, pid = demo["headers"], demo["project"]["id"]
    water = demo["by_role"]["water"][0]["id"]
    r = client.post(f"/api/v1/projects/{pid}/analysis/flood-susceptibility", json={"dem_layer_id": water}, headers=h)
    assert r.json()["status"] == "failed" and "raster" in r.json()["error_message"]


def test_cancel_queued_run(client: TestClient, demo: dict, monkeypatch) -> None:
    from app.services.analysis import runner

    monkeypatch.setattr(runner, "submit", lambda run_id, sync=None: None)  # laisse le run en file
    h, pid = demo["headers"], demo["project"]["id"]
    run = client.post(f"/api/v1/projects/{pid}/analysis/vector", json={"operation": "area"}, headers=h).json()
    assert run["status"] == "queued"
    cancelled = client.post(f"/api/v1/analysis/{run['id']}/cancel", headers=h).json()
    assert cancelled["status"] == "cancelled"
    runner.execute(run["id"])  # un worker qui le récupère ensuite ne l'exécute pas
    assert client.get(f"/api/v1/analysis/{run['id']}", headers=h).json()["status"] == "cancelled"


def test_access_control_between_users(client: TestClient, demo: dict) -> None:
    other = register(client)
    pid = demo["project"]["id"]
    layer_id = demo["layers"][0]["id"]
    assert client.get(f"/api/v1/projects/{pid}", headers=other).status_code == 404
    assert client.get(f"/api/v1/projects/{pid}/layers", headers=other).status_code == 404
    assert client.get(f"/api/v1/layers/{layer_id}/geojson", headers=other).status_code == 404
    assert client.delete(f"/api/v1/layers/{layer_id}", headers=other).status_code == 404
    assert client.post(f"/api/v1/projects/{pid}/analysis/vector", json={"operation": "area"},
                       headers=other).status_code == 404
    assert client.post(f"/api/v1/projects/{pid}/assistant/chat", json={"message": "superficie"},
                       headers=other).status_code == 404
    # Couche d'un autre projet référencée dans mon propre projet → refus
    mine = client.post("/api/v1/projects", json={"name": "Mien", "study_area": ZONE}, headers=other).json()
    r = client.post(f"/api/v1/projects/{mine['id']}/analysis/vector",
                    json={"operation": "count", "layer_id": layer_id}, headers=other).json()
    assert r["status"] == "failed" and "introuvable" in r["error_message"]
    assert client.get("/api/v1/admin/users", headers=other).status_code == 403


def test_admin_endpoints(client: TestClient) -> None:
    login = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "AdminPass123"})
    h = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert login.json()["user"]["role"] == "admin"
    users = client.get("/api/v1/admin/users", headers=h).json()
    assert any(u["email"] == "admin@example.com" for u in users)
    status = client.get("/api/v1/admin/status", headers=h).json()
    assert status["database"]["ok"] and status["limits"]["max_upload_mb"] > 0
    audit = client.get("/api/v1/admin/audit", headers=h).json()
    assert any(a["action"] == "auth.login" for a in audit)
    me = login.json()["user"]["id"]
    assert client.patch(f"/api/v1/admin/users/{me}", json={"is_active": False}, headers=h).status_code == 409


def test_layer_delete_removes_file(client: TestClient, demo: dict) -> None:
    from app.core.db import session_factory
    from app.models import DataLayer
    from app.services import storage

    h = demo["headers"]
    lid = demo["by_role"]["roads"][0]["id"]
    s = session_factory()()
    key = s.get(DataLayer, lid).storage_key
    s.close()
    assert storage.resolve(key).exists()
    assert client.delete(f"/api/v1/layers/{lid}", headers=h).status_code == 204
    assert not storage.resolve(key).exists()


def test_storage_path_traversal_guard() -> None:
    import pytest

    from app.services import storage

    with pytest.raises(storage.StorageError):
        storage.resolve("../../etc/passwd")
    with pytest.raises(storage.StorageError):
        storage.new_key("uploads", "../x", "tif")


def test_settings_parse_env_strings(monkeypatch) -> None:
    from app.core.config import Settings

    monkeypatch.setenv("CORS_ORIGINS", "http://a.test, http://b.test")
    monkeypatch.setenv("DATABASE_URL", "")
    s = Settings()
    assert s.cors_origins == ["http://a.test", "http://b.test"]
    assert s.database_url.startswith("sqlite:///")
