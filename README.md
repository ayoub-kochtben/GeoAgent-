# GeoAgent AI

**A multi-agent territorial intelligence web platform**: an interactive map, reproducible geospatial and
satellite analyses, and a natural-language assistant orchestrated with LangGraph.

> The LLM **orchestrates** tasks, picks the tools and explains the results. Areas, distances, indices and
> scores are computed by **deterministic GIS code** (GeoPandas, Shapely, Rasterio, PyProj) and are never
> made up by the model.

Demo territory: **Sfax, Tunisia**, with a **clearly labelled synthetic** dataset and a **real Sentinel-2**
integration (open STAC catalogue, no API key required).

🇫🇷 Version française : [README.fr.md](README.fr.md)

![Assistant and flood susceptibility](docs/screenshots/assistant-inondation.jpg)

## Screenshots

| Selection by distance through the assistant | Real Sentinel-2 NDVI (Sfax, 2026-11-22) |
|---|---|
| ![Selection by distance](docs/screenshots/assistant-distance.jpg) | ![Sentinel-2 NDVI](docs/screenshots/ndvi-sentinel2-reel.jpg) |
| **Potential change detection** | **Flood susceptibility map** |
| ![Change detection](docs/screenshots/detection-changements.jpg) | ![Flood susceptibility](docs/screenshots/risque-inondation.jpg) |
| **Dashboard** | **Sign-in page** |
| ![Dashboard](docs/screenshots/dashboard.jpg) | ![Sign-in](docs/screenshots/login.jpg) |

Sample PDF report: [docs/exemple-rapport-inondation.pdf](docs/exemple-rapport-inondation.pdf).

---

## Features

| Module | What it does |
|---|---|
| **Map** (Leaflet + Geoman) | OSM/CARTO basemaps with attribution, scale bar, cursor coordinates, place search (Nominatim) or "lat, lon", draw/edit/delete a study area (rectangle, polygon), GeoJSON import/export of the area, toggleable and reorderable layers, legends, attribute popups (rendered without HTML) |
| **Projects & data** | Projects with a study area, CRS, layers, analyses, reports and history. Import **GeoJSON, GeoPackage, zipped Shapefile, GeoTIFF** with a **preview before validation**; export to GeoJSON / GeoPackage / GeoTIFF |
| **Vector analysis** | Area/perimeter, distance, buffer, intersection/union/difference, counts and density per km², clipping, "within N m" selection, controlled geometry validation/repair, always in the **local UTM CRS** |
| **Raster & terrain** | Read, clip, reproject, statistics, slope (°), classification with configurable thresholds |
| **Satellite** | Sentinel-2 L2A search (date, cloud cover, tile), **windowed** import of the red/NIR bands over the area, **NDVI** (NoData, division by zero, L2A scale/offset) |
| **Change detection** | Two periods, spatial alignment, controlled resampling, difference, "decrease / stable / increase" **potential** classes, areas |
| **Flood** | **Indicative** multi-criteria susceptibility (elevation, slope, distance to watercourses), documented and editable weights, explicit refusal without a DEM, contributing factors, limitations, mandatory disclaimer |
| **GeoAgent assistant** | LangGraph graph: orchestrator → data agent → Map/Satellite/Risk/Report agents → planning → verified synthesis; asks for clarification when the request is ambiguous; shows steps, sources, assumptions, warnings and missing data |
| **PDF reports** | Project, area, period, question, summary, sources and dates, method and parameters, map and legend, indicators, interpretation, limitations, recommendations, versions |
| **Job tracking** | ID, status (`queued/running/succeeded/failed/cancelled`), steps, progress, timeout, **cancellation**, parameters and algorithm version, SSE |
| **Administration** | Users (roles, activation), service health and limits, audit log |

## Architecture

```text
Angular 21 (standalone, signals, Leaflet) ──/api/v1──▶ FastAPI
                                                      ├─ JWT auth + bcrypt, server-side access control
                                                      ├─ Projects / Layers / Reports
                                                      ├─ Deterministic GIS services (vector, raster, satellite, flood)
                                                      ├─ Tracked execution (bounded pool, timeout, cancellation)
                                                      └─ LangGraph: orchestrator → data_agent → executor → planning → synthesis
                                                              └─ typed tools (Pydantic) → GIS services
                      PostgreSQL + PostGIS (GiST) │ file storage outside public dir │ OpenAI-compatible LLM (Ollama)
```

More details (in French): [architecture](docs/architecture.md) · [API](docs/api.md) ·
[data sources](docs/data-sources.md) · [flood method](docs/methods/flood-susceptibility.md) ·
[decision records](docs/decisions/).

## Tech stack

- **Frontend**: Angular 21 (standalone components, signals), Leaflet, Leaflet-Geoman
- **Backend**: Python 3.11+, FastAPI, SQLAlchemy + Alembic, Pydantic
- **GIS**: GeoPandas, Shapely, Rasterio, PyProj, pyogrio (GDAL/PROJ ship with the wheels)
- **Agents**: LangGraph, any OpenAI-compatible `/chat/completions` API (Ollama, vLLM, LM Studio…)
- **Database**: PostgreSQL + PostGIS (Docker) or SQLite (local development)

## Quick start

### Option A: Docker Compose (PostGIS)

```bash
cp .env.example .env        # set POSTGRES_PASSWORD and JWT_SECRET
docker compose up --build
```

- App: http://localhost:8080 · API docs: http://localhost:8000/api/v1/docs
- The assistant uses Ollama on the host (`host.docker.internal:11434`); without Ollama it falls back to rule-based mode.

### Option B: Local, without Docker (SQLite, development)

Requirements: Python 3.11+, Node 20+ (tested with Python 3.12, Node 22, Angular 21). The `rasterio`,
`pyogrio` and `pyproj` wheels bundle GDAL/PROJ, so no system install is needed.

```bash
cp .env.example .env                       # JWT_SECRET; empty DATABASE_URL => SQLite data/geoagent.db
cd backend
python -m venv .venv && .venv/Scripts/activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements-dev.txt
python -m scripts.generate_demo_data       # (already committed) regenerates data/samples
uvicorn app.main:app --port 8002           # Alembic migrations run at startup

cd ../frontend
npm install
API_URL=http://localhost:8002 npm start    # http://localhost:4200
```

Then: create an account → **Load the demo project** → Map Explorer.

### LLM (optional)

Any OpenAI-compatible `/chat/completions` API (Ollama, vLLM, LM Studio…):

```env
LLM_PROVIDER=ollama
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen2.5:7b
LLM_PLANNING_MODE=fallback   # rules first, LLM for unrecognised requests; "always" = always use the LLM
LLM_EXPLAIN=false            # true: LLM rewording, rejected if it contains a number that was not computed
```

`LLM_PROVIDER=none` runs without an LLM (FR/EN intent parser), which is handy for testing the tools.

## Tests

```bash
cd backend && pytest            # 60 tests: GIS tools, raster, import, API, permissions, LangGraph (mocked LLM), E2E
cd backend && ruff check .
cd frontend && npx ng test --watch=false   # 20 tests: services, interceptor, forms, import, states, chat
```

The tests use no Internet access and no paid service (satellite source and geocoding disabled, LLM mocked).

## Security (summary)

bcrypt (12 rounds) · expiring JWT + refresh · ownership check on every resource (404 without leaking
existence) · server-side roles · strict Pydantic validation · restricted CORS · secrets in `.env` (never
committed) · size and rate limits (login) · real file-signature checks · ZIP Slip and ZIP bomb protection ·
server-generated file names · storage outside the public directory · parameterised ORM · audit log · a
deleted project's files are removed · no agent tool can run a command · user text and imported files are
treated as **data**, never as instructions.

## Known limitations

- The demo data is **synthetic**: it does not describe the real terrain of Sfax.
- Flood susceptibility is **indicative**: there is no hydrological model and the weights are not calibrated.
- NDVI has no SCL cloud mask (a warning is shown); the search already filters by cloud cover.
- Jobs run in a thread pool inside a single instance; a queue (Redis/RQ) is planned for multi-instance setups.
- The token is stored in `localStorage` (a simplicity trade-off, see ADR-003).

## License

[MIT](LICENSE) © 2026 Ayoub Kochtben
