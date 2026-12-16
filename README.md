# GeoAgent AI

**Plateforme web d'intelligence territoriale multi-agents** : carte interactive, analyses géospatiales et
satellitaires reproductibles, et un assistant en langage naturel orchestré par LangGraph.

> Le LLM **orchestre** les tâches, choisit les outils et explique. Les surfaces, distances, indices et
> scores sont calculés par du **code SIG déterministe** (GeoPandas, Shapely, Rasterio, PyProj) — jamais
> inventés par le modèle.

Territoire de démonstration : **Tunisie / Sfax**, avec un jeu de données **synthétique clairement étiqueté**
et une intégration **Sentinel-2 réelle** (catalogue STAC ouvert, sans clé).

![Assistant et susceptibilité aux inondations](docs/screenshots/assistant-inondation.jpg)

| Sélection par distance via l'assistant | NDVI réel Sentinel-2 (Sfax, 22/11/2026) |
|---|---|
| ![](docs/screenshots/assistant-distance.jpg) | ![](docs/screenshots/ndvi-sentinel2-reel.jpg) |
| **Détection de changements potentiels** | **Tableau de bord** |
| ![](docs/screenshots/detection-changements.jpg) | ![](docs/screenshots/dashboard.jpg) |

Rapport PDF d'exemple : [docs/exemple-rapport-inondation.pdf](docs/exemple-rapport-inondation.pdf).

---

## Fonctionnalités

| Module | Contenu |
|---|---|
| **Carte** (Leaflet + Geoman) | Fonds OSM/CARTO avec attribution, échelle, coordonnées du curseur, recherche de lieux (Nominatim) ou « lat, lon », dessin/édition/suppression d'une zone (rectangle, polygone), import/export de la zone en GeoJSON, couches activables et réordonnables, légendes, popups d'attributs (rendus sans HTML) |
| **Projets & données** | Projets avec zone d'étude, CRS, couches, analyses, rapports et historique. Import **GeoJSON, GeoPackage, Shapefile ZIP, GeoTIFF** avec **aperçu avant validation** ; export GeoJSON / GeoPackage / GeoTIFF |
| **Analyses vectorielles** | Surface/périmètre, distance, buffer, intersection/union/différence, comptage et densité/km², découpage, sélection « à moins de N m », validation/réparation contrôlée des géométries — toujours dans le **CRS UTM local** |
| **Raster & terrain** | Lecture, découpage, reprojection, statistiques, pente (°), classification par seuils configurables |
| **Satellite** | Recherche Sentinel-2 L2A (date, nuages, tuile), import **fenêtré** des bandes rouge/PIR sur la zone, **NDVI** (NoData, division par zéro, échelle/offset L2A) |
| **Changements** | Deux périodes, alignement spatial, ré-échantillonnage contrôlé, différence, classes « diminution / stable / augmentation **potentielle** », surfaces |
| **Inondation** | Susceptibilité **indicative** multicritère (altitude, pente, distance aux cours d'eau), pondérations documentées et modifiables, refus explicite sans MNT, facteurs contributifs, limites, avertissement obligatoire |
| **Assistant GeoAgent** | Graphe LangGraph : orchestrateur → agent données → agents Map/Satellite/Risk/Report → planning → synthèse vérifiée ; clarification si ambigu ; étapes, sources, hypothèses, avertissements et données manquantes affichés |
| **Rapports PDF** | Projet, zone, période, question, résumé, sources et dates, méthode et paramètres, carte et légende, indicateurs, interprétation, limites, recommandations, versions |
| **Suivi des traitements** | Identifiant, statut (`queued/running/succeeded/failed/cancelled`), étapes, progression, timeout, **annulation**, paramètres et version d'algorithme, SSE |
| **Administration** | Utilisateurs (rôles, activation), état des services et limites, journal d'audit |

## Architecture

```text
Angular 21 (standalone, signals, Leaflet) ──/api/v1──▶ FastAPI
                                                      ├─ Auth JWT + bcrypt, contrôle d'accès serveur
                                                      ├─ Projets / Couches / Rapports
                                                      ├─ Services SIG déterministes (vector, raster, satellite, flood)
                                                      ├─ Exécution suivie (pool borné, timeout, annulation)
                                                      └─ LangGraph : orchestrator → data_agent → executor → planning → synthesis
                                                              └─ outils typés (Pydantic) → services SIG
                      PostgreSQL + PostGIS (GiST) │ stockage fichiers hors public │ LLM compatible OpenAI (Ollama)
```

Détails : [docs/architecture.md](docs/architecture.md) · API : [docs/api.md](docs/api.md) ·
données : [docs/data-sources.md](docs/data-sources.md) · méthode inondation :
[docs/methods/flood-susceptibility.md](docs/methods/flood-susceptibility.md) · décisions : [docs/decisions/](docs/decisions/).

## Démarrage rapide

### Option A — Docker Compose (PostGIS)

```bash
cp .env.example .env        # renseigner POSTGRES_PASSWORD et JWT_SECRET
docker compose up --build
```

- Application : http://localhost:8080 · API : http://localhost:8000/api/v1/docs
- L'assistant utilise Ollama sur l'hôte (`host.docker.internal:11434`) ; sans Ollama il passe en mode règles.

### Option B — Local sans Docker (SQLite, développement)

Prérequis : Python 3.11+, Node 20+ (testé avec Python 3.12, Node 22, Angular 21). Les roues
`rasterio`, `pyogrio` et `pyproj` embarquent GDAL/PROJ : aucune installation système n'est nécessaire.

```bash
cp .env.example .env                       # JWT_SECRET ; DATABASE_URL vide => SQLite data/geoagent.db
cd backend
python -m venv .venv && .venv/Scripts/activate      # Linux/macOS : source .venv/bin/activate
pip install -r requirements-dev.txt
python -m scripts.generate_demo_data       # (déjà versionné) régénère data/samples
uvicorn app.main:app --port 8002           # migrations Alembic appliquées au démarrage

cd ../frontend
npm install
API_URL=http://localhost:8002 npm start    # http://localhost:4200
```

Puis : créer un compte → **Charger le projet de démonstration** → Map Explorer.

### LLM (facultatif)

Toute API `/chat/completions` compatible OpenAI (Ollama, vLLM, LM Studio…) :

```env
LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen2.5:7b
LLM_PLANNING_MODE=fallback   # règles d'abord, LLM pour les demandes non reconnues ; "always" = LLM systématique
LLM_EXPLAIN=false            # true : reformulation par le LLM, rejetée si elle contient un chiffre non calculé
```

`LLM_PROVIDER=none` : mode sans LLM (analyseur d'intentions FR/EN), utile pour tester les outils.

## Tests

```bash
cd backend && pytest            # 60 tests : outils SIG, raster, import, API, permissions, LangGraph (LLM simulé), E2E
cd backend && ruff check .
cd frontend && npx ng test --watch=false   # 20 tests : services, intercepteur, formulaires, import, états, chat
```

Les tests n'utilisent ni Internet ni service payant (source satellite et géocodage désactivés, LLM simulé).

## Sécurité (résumé)

bcrypt (12 tours) · JWT expirant + renouvellement · contrôle d'appartenance sur chaque ressource (404 sans fuite
d'existence) · rôles côté serveur · validation Pydantic stricte · CORS restreint · secrets en `.env`
(jamais versionné) · limite de taille et de fréquence (connexion) · signature réelle des fichiers · anti ZIP Slip
et bombes ZIP · noms de fichiers générés côté serveur · stockage hors répertoire public · ORM paramétré · audit ·
suppression des fichiers d'un projet supprimé · aucun outil agentique ne peut exécuter de commande · le texte
utilisateur et les fichiers importés sont des **données**, jamais des instructions.

## Limites connues

- Données de démonstration **synthétiques** : elles ne décrivent pas le terrain réel de Sfax.
- Susceptibilité aux inondations **indicative** : pas de modèle hydrologique, pondérations non calibrées.
- NDVI sans masque de nuages SCL (avertissement affiché) ; la recherche filtre déjà par couverture nuageuse.
- Exécution des traitements dans un pool de threads d'une instance ; une file (Redis/RQ) est prévue pour le multi-instance.
- Jeton stocké en `localStorage` (choix de simplicité, voir ADR-003).

## Licence et attributions

Code : MIT. Fonds de carte © OpenStreetMap contributors, © CARTO. Données Sentinel-2 : Copernicus (licence ouverte).
Géocodage : Nominatim (OSM). Jeu de démonstration : synthétique, CC0.
