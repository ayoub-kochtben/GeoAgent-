# Décisions d'architecture (ADR)

## ADR-001 — Outils déterministes, LLM orchestrateur

**Contexte** : le cahier des charges interdit au LLM de produire des résultats chiffrés.
**Décision** : les agents spécialisés sont des dispatchers vers des outils Python typés ; le LLM ne produit que
des plans validés (liste blanche, schémas Pydantic, limite d'étapes) et, optionnellement, une reformulation
rejetée si elle introduit un nombre absent des faits calculés.
**Conséquence** : résultats reproductibles et testables ; l'assistant fonctionne aussi sans LLM.

## ADR-002 — Planification hybride règles + LLM (`LLM_PLANNING_MODE=fallback`)

**Contexte** : sur la machine de développement (CPU), qwen2.5:7b met ~60–100 s et qwen3:8b ~145 s par plan,
alors que les demandes courantes sont reconnues instantanément par un analyseur d'intentions.
**Décision** : par défaut, règles d'abord et LLM seulement pour les demandes non reconnues ; `always` disponible
lorsque le matériel le permet. Les deux voies produisent le même format de plan, validé de la même façon.

## ADR-003 — Jeton JWT en `localStorage`

**Décision** : simplicité pour une SPA servie sur le même domaine que l'API (proxy nginx), jetons courts (60 min)
et renouvellement explicite. **Alternative** pour la production : cookie `HttpOnly; Secure; SameSite=Strict` +
protection CSRF, ou jeton de rafraîchissement en cookie.

## ADR-004 — PostGIS en production, SQLite en repli

**Décision** : un `TypeDecorator` `Geometry` émet `geometry(Geometry,4326)` sur PostgreSQL (index GiST créés
par la migration) et du WKT sur SQLite. Les calculs spatiaux sont faits en Python (GeoPandas/Shapely/Rasterio),
la base sert au stockage, aux filtres et à l'indexation. Permet des tests rapides sans Docker.

## ADR-005 — Jobs en pool de threads borné

**Décision** : `ThreadPoolExecutor(MAX_CONCURRENT_JOBS)` + état persistant en base (statut, étapes, annulation
coopérative, timeout). **Évolution** : remplacer `submit()` par une file Redis/RQ ou Celery en multi-instance,
sans changer l'API.

## ADR-006 — Sentinel-2 via Earth Search (STAC, sans clé)

**Décision** : catalogue public, COG lisibles par fenêtre (pas de téléchargement de tuiles entières).
URL configurable pour Copernicus Data Space ou un autre catalogue STAC ; secrets uniquement côté serveur.
