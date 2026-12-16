# Sources de données et licences

## Jeu de démonstration (synthétique)

Généré par `backend/scripts/generate_demo_data.py` (graine fixe, reproductible). Catalogue complet avec emprise,
CRS, résolution et limites : [`data/samples/catalog.json`](../data/samples/catalog.json).

| Fichier | Contenu | CRS | Résolution |
|---|---|---|---|
| `sfax_study_area.geojson` | Zone d'étude ≈ 85 km² au nord-ouest de Sfax | EPSG:4326 | — |
| `sfax_roads_synthetic.geojson` | 7 routes en étoile + 1 transversale | EPSG:4326 | — |
| `sfax_buildings_synthetic.geojson` | 450 bâtiments rectangulaires, densité décroissante depuis un centre | EPSG:4326 | — |
| `sfax_wadi_synthetic.geojson` | Un oued sinueux NO → SE | EPSG:4326 | — |
| `sfax_dem_synthetic.tif` | MNT : pente régionale vers le SE, vallée de l'oued, collines, bruit, bande NoData | EPSG:32632 | 30 m |
| `sfax_s2like_2024-03-15.tif` / `2025-03-15.tif` | 2 bandes (rouge, PIR) type Sentinel-2, ×10 000 ; en 2025 une baisse et une hausse de végétation localisées | EPSG:32632 | 20 m |

- **Source** : synthétique (aucune donnée réelle). **Licence** : CC0 1.0. **Création** : 2026-12-16.
- **Limites** : ne décrit pas le terrain réel ; les résultats servent uniquement à démontrer les traitements.
  L'interface, l'assistant et les rapports l'indiquent systématiquement (« synthétique »).

## Sources ouvertes en direct

| Source | Usage | Accès | Licence / conditions |
|---|---|---|---|
| OpenStreetMap tiles | Fond de carte | `tile.openstreetmap.org` | © OpenStreetMap contributors (ODbL), attribution affichée |
| CARTO basemaps | Fond clair | `basemaps.cartocdn.com` | © CARTO, © OSM |
| Earth Search (Element 84) | Catalogue STAC Sentinel-2 L2A, COG | `STAC_SEARCH_URL`, sans clé | Données Copernicus Sentinel, licence ouverte |
| Nominatim | Géocodage | `GEOCODER_URL`, via le backend | Politique d'usage OSMF : faible volume, User-Agent générique |

Sentinel-2 L2A : bandes B04 (rouge) et B08 (PIR) à 10 m ; l'échelle (0,0001) et l'offset (−0,1 depuis la baseline
04.00) sont lus dans les métadonnées `raster:bands` et appliqués au NDVI. Seule la fenêtre couvrant la zone
d'étude est lue (COG, requêtes HTTP partielles).

Une source nécessitant des identifiants (ex. Copernicus Data Space) se configure côté serveur via
`STAC_SEARCH_URL` et des variables d'environnement — jamais dans le frontend. Si la source est indisponible,
l'interface le signale et propose le projet de démonstration (données d'exemple étiquetées).

## Données d'altitude réelles (à intégrer par l'utilisateur)

Pour une analyse réelle, importer un MNT GeoTIFF (ex. Copernicus DEM GLO-30, SRTM 1″) via l'import de couche ;
le rôle `dem` est proposé automatiquement si le nom contient `dem`, `mnt`, `srtm`, `altitude`…
