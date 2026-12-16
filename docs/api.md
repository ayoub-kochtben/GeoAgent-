# API REST — `/api/v1`

Documentation interactive OpenAPI : `GET /api/v1/docs`. Toutes les routes (sauf `auth/register`, `auth/login`,
`health`) exigent `Authorization: Bearer <jwt>`. Une ressource d'un autre utilisateur renvoie **404**.
Erreurs : `{"detail": "message lisible", "errors": [...]}`.

## Authentification
| Méthode | Route | Description |
|---|---|---|
| POST | `/auth/register` | `{email, password (≥8, lettres+chiffres), full_name}` → jeton |
| POST | `/auth/login` | `{email, password}` → `{access_token, expires_in, user}` (limité en fréquence) |
| GET | `/auth/me` | Utilisateur courant |
| POST | `/auth/refresh` | Nouveau jeton (renouvellement) |

## Projets
| Méthode | Route | Description |
|---|---|---|
| GET | `/projects?page&size&q` | Liste paginée |
| POST | `/projects` | `{name, description, study_area?: GeoJSON Polygon}` |
| GET / PATCH / DELETE | `/projects/{id}` | PATCH : `name`, `description`, `study_area`, `clear_study_area` |
| GET | `/projects/{id}/study-area.geojson` | Export de la zone |
| POST | `/demo/project` | Crée le projet de démonstration (données synthétiques) |

## Couches
| Méthode | Route | Description |
|---|---|---|
| GET | `/projects/{id}/layers` | Couches du projet |
| POST | `/projects/{id}/layers/preview` | multipart `file`, `crs?`, `repair?` → aperçu validé, **rien n'est enregistré** |
| POST | `/projects/{id}/layers/upload` | multipart `file`, `crs?`, `repair?`, `role?`, `name?` |
| GET / PATCH / DELETE | `/layers/{id}` | PATCH : `name`, `role` |
| GET | `/layers/{id}/geojson` | Vecteur en GeoJSON (`?download=true`) |
| GET | `/layers/{id}/preview.png` | Raster colorisé EPSG:3857 ; en-têtes `X-Bounds` (lat/lon) et `X-Legend` |
| GET | `/layers/{id}/download` · `/download.gpkg` | Fichier natif (GeoJSON/GeoTIFF) · GeoPackage |

## Analyses (renvoient un `AnalysisRun`, 202)
| Route | Corps |
|---|---|
| `POST /projects/{id}/analysis/vector` | `{operation: area\|distance\|buffer\|intersection\|union\|difference\|count\|clip\|within_distance\|validate, layer_id?, other_layer_id?, distance_m?, repair?}` |
| `POST /projects/{id}/analysis/terrain` | `{dem_layer_id, operation: stats\|slope\|classify, thresholds[], clip_to_zone, band}` |
| `POST /projects/{id}/analysis/ndvi` | `{layer_id, red_band?, nir_band?, clip_to_zone}` |
| `POST /projects/{id}/analysis/change-detection` | `{layer_a_id, layer_b_id, mode: ndvi\|band, threshold, band}` |
| `POST /projects/{id}/analysis/flood-susceptibility` | `{dem_layer_id, water_layer_id?, weights?, thresholds?[2]}` |
| `GET /projects/{id}/analysis?analysis_type&status` | Historique paginé |
| `GET /analysis/{run_id}` | Statut, étapes, progression, résultat, faits, avertissements |
| `POST /analysis/{run_id}/cancel` | Annulation |
| `GET /analysis/{run_id}/events` | Progression en Server-Sent Events |

`AnalysisRun.result` contient toujours `sources` (couches, origine, date, synthétique), `algorithm_version`
et `duration_s`, plus les indicateurs propres à l'analyse.

## Satellite
| Route | Description |
|---|---|
| `POST /projects/{id}/satellite/search` | `{start, end, max_cloud, limit}` → scènes (date, nuages, tuile) ; `available:false` si la source est indisponible |
| `POST /projects/{id}/satellite/import` | `{item_id}` → couche raster 2 bandes (rouge, PIR) découpée à la zone |

## Assistant
| Route | Description |
|---|---|
| `POST /projects/{id}/assistant/chat` | `{message, conversation_id?}` → message assistant avec `tool_metadata` : `text, explanation, kind, steps, facts, sources, assumptions, warnings, missing_data, recommendations, output_layer_ids, run_ids, report_id, planner, plan` |
| `GET /projects/{id}/conversations` | Conversations du projet |
| `GET /conversations/{id}` | Messages |

## Rapports
| Route | Description |
|---|---|
| `POST /projects/{id}/reports` | `{analysis_run_id?, title?, question?}` → PDF généré |
| `GET /reports?project_id` | Liste |
| `GET /reports/{id}` · `/download` | Métadonnées · PDF |

## Système et administration
| Route | Description |
|---|---|
| `GET /health` | API + base (+ version PostGIS) |
| `GET /dashboard` | Compteurs réels, derniers runs, runs actifs, zones récentes, alertes, services |
| `GET /geocode?q=` | « lat, lon » analysé localement, sinon Nominatim |
| `GET /admin/users` · `PATCH /admin/users/{id}` | Rôle / activation (admin) |
| `GET /admin/status` · `GET /admin/audit` | Services, jobs, limites · journal d'audit (admin) |
