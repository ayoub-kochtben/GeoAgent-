# Architecture

## Vue d'ensemble

```text
frontend/ (Angular 21)                      backend/ (FastAPI, Python 3.12)
├─ core/     auth, intercepteur, API,       ├─ app/api/         routes REST (/api/v1)
│            contexte projet (signals)      ├─ app/core/        config, DB, sécurité, migrations, type géométrie
├─ shared/   carte Leaflet, états UI,       ├─ app/models/      SQLAlchemy 2
│            suivi de traitement, toasts    ├─ app/schemas/     Pydantic (API + paramètres d'analyses)
├─ layout/   navigation                     ├─ app/services/
└─ features/ dashboard, map-explorer,       │   ├─ geospatial/  CRS, vecteur, import sécurisé, inondation
             assistant, satellite, risk,    │   ├─ raster/      lecture, découpage, reprojection, pente, classes
             change, projects, reports,     │   ├─ satellite/   STAC Sentinel-2, NDVI, changements
             settings                       │   ├─ analysis/    exécuteurs, runner (jobs), faits & recommandations
                                            │   └─ reports/     rendu carto (matplotlib) + PDF (ReportLab)
                                            ├─ app/agents/      LangGraph (état, nœuds, outils, LLM)
                                            ├─ migrations/      Alembic
                                            └─ tests/
```

## Principe directeur

Le LLM n'effectue **aucun calcul**. Il produit au plus :
1. un **plan** d'appels d'outils, validé (liste blanche + schéma Pydantic + limite d'étapes) ;
2. une **reformulation** facultative des faits calculés, rejetée si elle contient un nombre absent des faits.

Les chiffres affichés proviennent exclusivement de `run.result`, produit par des fonctions déterministes testées.

## Graphe LangGraph

```text
START → orchestrator ─┬─ clarification / aide ──────────────────────────────┐
                      └─ data_agent → executor → planning → synthesis ◀──────┘ → END
```

| Nœud | Rôle (cahier des charges §5) |
|---|---|
| `orchestrator` | Intention → plan. Mode `fallback` : règles d'abord (instantané), LLM si la demande n'est pas reconnue ; mode `always` : LLM puis règles en secours. Clarification si ambigu. |
| `data_agent` | *Geospatial Data Agent* : résout les références de couches (id ou rôle `buildings`, `roads`, `water`, `dem`, `satellite`, `satellite#older/newer`), vérifie zone et données ; bloque une étape sans données essentielles. |
| `executor` | Dispatch vers les outils de l'agent responsable : *Map Analysis*, *Satellite Analysis*, *Risk Assessment*, *Report*. Limite d'étapes. |
| `planning` | *Planning Agent* : pistes d'action prudentes dérivées des résultats. |
| `synthesis` | Réponse structurée : texte, étapes, faits, sources, hypothèses, avertissements, données manquantes, couches produites, rapport. |

Les « agents » spécialisés sont des dispatchers vers des **outils typés**, pas des LLM autonomes qui
s'échangent des messages (éviter la redondance, §5).

État typé (`app/agents/state.py`) : `user_id, project_id, request_id, user_query, study_area,
selected_period, available_layers, execution_plan, tool_results, missing_data, warnings, final_response,
report_id, execution_status` (+ `previous_results`, `planner`, `step_count`).

## Exécution des traitements

`services/analysis/runner.py` :
- création d'un `AnalysisRun` (`queued`) avec paramètres validés et version d'algorithme ;
- exécution dans un `ThreadPoolExecutor` borné (`MAX_CONCURRENT_JOBS`), session DB dédiée ;
- étapes horodatées et progression en base, annulation coopérative (vérifiée à chaque étape), timeout ;
- statut final `succeeded / failed / cancelled` avec message d'erreur compréhensible ;
- progression consultable par sondage (`GET /analysis/{id}`) ou SSE (`GET /analysis/{id}/events`).

L'assistant exécute les mêmes runs de façon synchrone (`run_and_wait`) : traçabilité identique.

## Données et stockage

- **PostGIS** (Docker) : géométries `geometry(Geometry, 4326)` + index **GiST** sur `projects.study_area_geometry`
  et `data_layers.bounds`. Un `TypeDecorator` permet le repli **SQLite** (WKT) pour le développement et les tests.
- Fichiers dans `DATA_DIR/{uploads,outputs,reports}/<projet>/<uuid>.<ext>` ; la base ne stocke que la clé.
  Toute résolution de chemin vérifie qu'il reste sous `DATA_DIR`.
- Vecteurs normalisés en GeoJSON EPSG:4326 ; rasters conservés en GeoTIFF (CRS natif).
- Suppression d'un projet : cascade en base + suppression des fichiers du projet.

## Mesures et CRS

Toute mesure métrique (surface, distance, buffer, pente, surfaces de classes) passe par la zone **UTM WGS84**
du centroïde (`EPSG:326xx/327xx`, EPSG:32632 pour Sfax). Les rasters géographiques sont reprojetés avant calcul.
Les aperçus cartographiques sont reprojetés en **EPSG:3857** pour un `L.imageOverlay` exact.

## Authentification

JWT HS256 (`JWT_EXPIRE_MINUTES`, 60 par défaut). **Renouvellement** : `POST /auth/refresh` échange un jeton
encore valide contre un nouveau ; le frontend l'appelle lorsque l'expiration est à moins de 10 minutes.
Un 401 déconnecte l'utilisateur. Rôles `user` / `admin` vérifiés côté serveur ; premier administrateur via
`BOOTSTRAP_ADMIN_EMAIL/PASSWORD`.

## Observabilité

Logs JSON (`request_id`, chemin, statut, durée), en-tête `X-Request-ID`, `GET /health` (API + base +
version PostGIS), `GET /admin/status` (LLM, jobs par statut, limites), journal d'audit en base.
