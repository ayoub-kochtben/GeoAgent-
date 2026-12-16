"""Scénario minimal de bout en bout (§12 du cahier des charges), via l'API publique :
connexion → projet → zone → couche d'exemple → analyse → résultat sur carte → assistant → rapport PDF.
"""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import SAMPLES


def test_minimal_end_to_end_scenario(client: TestClient) -> None:
    api = "/api/v1"
    # 1. se connecter
    client.post(f"{api}/auth/register", json={"email": "e2e@example.com", "password": "E2ePass123"})
    token = client.post(f"{api}/auth/login", json={"email": "e2e@example.com", "password": "E2ePass123"}).json()
    h = {"Authorization": f"Bearer {token['access_token']}"}

    # 2. créer un projet
    pid = client.post(f"{api}/projects", json={"name": "E2E Sfax"}, headers=h).json()["id"]

    # 3. dessiner une zone (rectangle autour de la zone de démonstration)
    zone = {"type": "Polygon", "coordinates": [[[10.66, 34.74], [10.76, 34.74], [10.76, 34.82], [10.66, 34.82],
                                                [10.66, 34.74]]]}
    project = client.patch(f"{api}/projects/{pid}", json={"study_area": zone}, headers=h).json()
    assert 80 < project["study_area_km2"] < 95

    # 4. charger une couche d'exemple (aperçu puis import)
    data = (SAMPLES / "sfax_buildings_synthetic.geojson").read_bytes()
    files = {"file": ("sfax_buildings_synthetic.geojson", data, "application/geo+json")}
    preview = client.post(f"{api}/projects/{pid}/layers/preview", files=files, headers=h).json()
    assert preview["feature_count"] == 450
    layer = client.post(f"{api}/projects/{pid}/layers/upload", files=files, data={"role": "buildings"}, headers=h).json()
    roads = client.post(f"{api}/projects/{pid}/layers/upload", headers=h, data={"role": "roads"}, files={
        "file": ("roads.geojson", (SAMPLES / "sfax_roads_synthetic.geojson").read_bytes(), "application/geo+json")}).json()

    # 5. exécuter une analyse
    run = client.post(f"{api}/projects/{pid}/analysis/vector", headers=h, json={
        "operation": "within_distance", "layer_id": layer["id"], "other_layer_id": roads["id"], "distance_m": 300}).json()
    assert run["status"] == "succeeded"
    assert 0 < run["result"]["selected_count"] <= 450

    # 6. visualiser le résultat sur la carte (couche de sortie servie en GeoJSON)
    out = client.get(f"{api}/layers/{run['output_layer_ids'][0]}/geojson", headers=h).json()
    assert len(out["features"]) == run["result"]["selected_count"]

    # 7. poser une question à l'assistant
    chat = client.post(f"{api}/projects/{pid}/assistant/chat", headers=h,
                       json={"message": "Combien de bâtiments dans la zone ?"}).json()
    meta = chat["message"]["tool_metadata"]
    assert meta["execution_status"] == "completed" and meta["run_ids"]
    assert any("entité(s)" in f and "/km²" in f for f in meta["facts"])

    # 8. générer et télécharger un rapport
    rep = client.post(f"{api}/projects/{pid}/reports", headers=h, json={"analysis_run_id": run["id"]}).json()
    pdf = client.get(f"{api}/reports/{rep['id']}/download", headers=h)
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
