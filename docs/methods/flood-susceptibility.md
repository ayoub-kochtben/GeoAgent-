# Méthode — susceptibilité indicative aux inondations (v1.0.0)

> **Estimation indicative de susceptibilité — ne constitue pas une prévision ni une alerte officielle.
> Validation par des données locales et des spécialistes nécessaire.**

Code : `backend/app/services/geospatial/flood.py` · tests : `backend/tests/test_raster_tools.py`.

## Pipeline

1. **Vérification des données** : la zone d'étude et un MNT sont **obligatoires** ; sans MNT l'analyse est
   refusée (aucun score produit). Couche de cours d'eau recommandée ; absente → facteur ignoré, confiance « faible ».
2. **Harmonisation** : le MNT est découpé à la zone puis reprojeté dans le CRS UTM local (résolution native
   conservée). Les cours d'eau sont reprojetés dans le même CRS et rasterisés sur la grille du MNT.
3. **Facteurs** :
   - altitude `z` (m) ;
   - pente `s` (°), différences finies centrées, plafonnée à 30° pour la normalisation ;
   - distance euclidienne aux cours d'eau `d` (m), plafonnée à 2 000 m.
4. **Normalisation min-max inversée** dans la zone : `f = 1 − (x − min) / (max − min)` (valeur basse ⇒ 1).
5. **Pondération linéaire** : `score = Σ wᵢ fᵢ`, poids renormalisés sur les facteurs disponibles.
6. **Classes** : faible `< 0,40`, modérée `[0,40 ; 0,65[`, élevée `≥ 0,65` (seuils modifiables).
7. **Restitution** : surfaces par classe (km², %), moyennes brutes des facteurs par classe, contributions pondérées
   en classe élevée, statistiques, limites, avertissement, export GeoTIFF et rapport PDF.

## Pondérations par défaut — hypothèses de démonstration

| Facteur | Poids | Justification (qualitative) |
|---|---|---|
| Altitude | 0,35 | Les points bas concentrent l'eau |
| Pente | 0,30 | Les pentes faibles ralentissent l'écoulement |
| Distance aux cours d'eau | 0,35 | Proximité du lit d'oued |

Ces valeurs **ne sont pas calibrées** sur des événements observés. Elles sont modifiables dans l'interface et
l'API (`weights`), et leur statut figure dans chaque résultat et rapport.

## Limites

- Pas de modélisation hydrologique : ni accumulation de flux, ni TWI, ni débit, ni précipitations.
- Normalisation relative à la zone : un même score n'a pas le même sens dans deux zones différentes.
- Sensibilité à la résolution, à la date et à la qualité du MNT (artefacts, bâti, végétation).
- Pas d'occupation du sol ni de données historiques dans cette version.

## Évolutions envisagées

Accumulation de flux / TWI (pysheds ou richdem), occupation du sol (ESA WorldCover), validation par
inondations historiques (ex. événements documentés à Sfax), méthode AHP avec matrice de comparaison documentée.
