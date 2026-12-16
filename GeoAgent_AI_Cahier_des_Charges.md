# Cahier des charges --- GeoAgent AI

## Plateforme intelligente d'analyse géospatiale multi-agents

**Version :** 1.0\
**Date :** Décembre 2026\
**Document destiné à :** Claude Code\
**Type de produit :** Application web full-stack, géospatial et IA
agentique

------------------------------------------------------------------------

## 1. Résumé du projet

GeoAgent AI est une plateforme web d'intelligence territoriale qui
permet à un utilisateur d'explorer un territoire, de sélectionner une
zone géographique, de lancer des analyses spatiales et satellitaires et
de poser des questions en langage naturel à un système multi-agents.

La plateforme doit combiner : - un système d'information géographique
(SIG) interactif ; - des données géographiques vectorielles et raster
; - des traitements géospatiaux reproductibles ; - une architecture
multi-agents orchestrée ; - un assistant conversationnel qui appelle des
outils spécialisés ; - des cartes thématiques, indicateurs et rapports
exportables.

**Principe fondamental :** le LLM orchestre les tâches, choisit les
outils et explique les résultats. Les calculs géographiques,
statistiques et indicateurs doivent être effectués par du code
déterministe et des bibliothèques SIG, jamais inventés par le LLM.

Le premier territoire de démonstration sera la Tunisie, avec une
attention particulière à Sfax. L'architecture doit néanmoins permettre
d'analyser d'autres régions du monde lorsque les données sont
disponibles.

## 2. Vision et objectifs

### 2.1 Objectif principal

Permettre à un utilisateur non spécialiste des SIG de demander, par
exemple :

> Analyse la zone sélectionnée autour de Sfax. Identifie les secteurs
> présentant une susceptibilité élevée aux inondations, explique les
> facteurs qui contribuent au résultat et génère un rapport
> cartographique.

Le système doit : 1. comprendre la demande ; 2. vérifier si les données
nécessaires existent ; 3. déterminer les analyses utiles ; 4. récupérer
ou charger les données autorisées ; 5. exécuter les traitements
géospatiaux ; 6. vérifier la qualité et la couverture des résultats ; 7.
présenter les résultats sur la carte ; 8. expliquer les limites et le
niveau de confiance ; 9. générer un rapport.

### 2.2 Objectifs spécifiques

-   Afficher et explorer une carte interactive.
-   Sélectionner une zone d'étude par dessin, recherche ou import de
    fichier.
-   Gérer des couches géographiques.
-   Charger des données GeoJSON, GeoPackage, Shapefile compressé et
    GeoTIFF.
-   Réaliser des analyses vectorielles et raster.
-   Calculer des indicateurs de végétation lorsque les bandes satellites
    requises sont disponibles.
-   Comparer des observations de périodes différentes.
-   Construire une analyse indicative de susceptibilité aux inondations.
-   Interagir avec les analyses en langage naturel.
-   Générer des rapports PDF et exporter les résultats géographiques.
-   Conserver l'historique des projets et analyses.

### 2.3 Hors périmètre de la première version

Ne pas présenter la première version comme : - un système certifié de
prévision météorologique ou d'alerte officielle ; - un outil remplaçant
les études hydrologiques ou l'expertise d'un ingénieur ; - un système de
détection universelle de bâtiments ou de routes sur toute image ; - une
plateforme de traitement temps réel de flux satellites ; - un outil de
décision réglementaire ou foncière.

Les résultats de risque doivent être nommés **susceptibilité
indicative** tant qu'une méthode validée, des données historiques et une
validation terrain ne justifient pas une autre appellation.

------------------------------------------------------------------------

## 3. Utilisateurs et rôles

### 3.1 Visiteur

-   Consulter la page de présentation.
-   Voir une démonstration limitée avec données d'exemple.

### 3.2 Utilisateur authentifié

-   Créer et gérer ses projets.
-   Sélectionner une zone d'étude.
-   Importer des données.
-   Lancer des analyses.
-   Utiliser l'assistant GeoAgent.
-   Consulter et exporter ses rapports.

### 3.3 Administrateur

-   Gérer les utilisateurs.
-   Consulter l'état des services.
-   Gérer les sources de données et paramètres globaux.
-   Consulter les journaux techniques et d'audit.
-   Gérer les limites d'import et de traitement.

Prévoir une gestion des rôles côté backend. Ne jamais se fier uniquement
aux contrôles du frontend.

------------------------------------------------------------------------

## 4. Périmètre fonctionnel

### Module A --- Tableau de bord

Créer un tableau de bord moderne affichant : - nombre de projets ; -
nombre d'analyses exécutées ; - dernières analyses ; - statut des
traitements en cours ; - zones d'étude récentes ; - accès rapide à la
carte et à l'assistant ; - alertes de données manquantes ou de services
indisponibles.

Les statistiques doivent provenir de la base de données et non de
valeurs fictives. Les données de démonstration doivent être clairement
identifiées.

### Module B --- Carte interactive

Utiliser Leaflet avec une bibliothèque de composants cartographiques
Angular compatible.

Fonctionnalités : - carte centrée sur la Tunisie au premier lancement
; - zoom, déplacement et contrôle des couches ; - fonds de carte
OpenStreetMap avec attribution visible ; - recherche de lieux et
coordonnées ; - affichage de l'échelle et des coordonnées du curseur ; -
sélection d'une zone par rectangle ou polygone ; - dessin, modification
et suppression d'une zone ; - affichage des limites administratives
disponibles ; - activation/désactivation et réorganisation des couches
; - légende adaptée à chaque couche ; - fenêtre d'information au clic
sur une entité ; - export de la zone sélectionnée en GeoJSON.

La carte doit rester utilisable sur ordinateur et tablette. Les
opérations coûteuses ne doivent pas bloquer l'interface.

### Module C --- Gestion des projets et des données

Un projet contient : - nom et description ; - zone d'étude (géométrie)
; - système de coordonnées de référence ; - couches importées ou
récupérées ; - analyses et résultats ; - rapports ; - historique des
actions.

Formats d'import initiaux : - GeoJSON ; - GeoPackage ; - Shapefile sous
forme ZIP avec ses fichiers associés ; - GeoTIFF pour les rasters.

Contrôles obligatoires à l'import : - extension et type réel du fichier
; - taille maximale configurable ; - géométrie valide ; - système de
coordonnées détecté ou demandé ; - limites spatiales et nombre d'entités
; - présence des fichiers nécessaires pour un Shapefile ; - protection
contre les archives malveillantes et les chemins ZIP dangereux.

Afficher un aperçu avant validation de l'import. Ne jamais exécuter de
fichier importé.

### Module D --- Analyses géospatiales

Implémenter des traitements fiables et testables.

#### D1. Analyses vectorielles

-   surface et périmètre d'une zone ;
-   distance entre objets ;
-   buffer autour d'une route, rivière ou infrastructure ;
-   intersection, union et différence ;
-   comptage des bâtiments ou objets dans une zone ;
-   calcul de densité par unité de surface ;
-   découpage d'une couche selon la zone d'étude ;
-   vérification et réparation contrôlée des géométries invalides.

Utiliser un système de coordonnées projeté approprié pour les calculs de
distance et de surface. Ne pas calculer des mètres directement sur des
coordonnées longitude/latitude.

#### D2. Analyses raster et terrain

-   lecture des rasters ;
-   reprojection et découpage ;
-   résolution et statistiques descriptives ;
-   calcul de pente à partir d'un modèle numérique de terrain ;
-   classification par seuils configurables ;
-   production d'une couche raster ou vectorielle de résultat.

Toute analyse doit enregistrer ses paramètres, sa source de données, sa
date et sa version d'algorithme.

### Module E --- Analyse satellitaire et environnementale

Prévoir une intégration progressive avec des sources ouvertes, notamment
Copernicus Data Space / Sentinel-2 et des jeux de données d'altitude
appropriés.

Fonctionnalités : - recherche d'images selon une zone et une période ; -
affichage des métadonnées : date, couverture, résolution, couverture
nuageuse si disponible ; - sélection de deux périodes ; - calcul du NDVI
si les bandes rouge et proche infrarouge sont disponibles ; -
comparaison des indices entre deux dates ; - détection simple de
changements par différence ou seuils configurables ; - visualisation de
la couche résultat et de sa légende.

Formule NDVI : NDVI = (NIR - Red) / (NIR + Red)

Gérer les pixels NoData, les divisions par zéro, les nuages et les
masques de qualité lorsque les données le permettent. Ne pas qualifier
automatiquement une différence d'image de déforestation ou de
construction : afficher « changement potentiel » et préciser la méthode.

Les identifiants et clés d'accès éventuels doivent être configurés côté
serveur dans les variables d'environnement. Ne pas intégrer de secrets
dans Angular.

Si une source externe est indisponible, proposer un mode données
d'exemple clairement étiqueté et expliquer que les résultats ne sont pas
issus d'une récupération en direct.

### Module F --- Analyse indicative de susceptibilité aux inondations

Cette fonctionnalité est prioritaire pour la démonstration, mais doit
être présentée avec prudence.

Facteurs potentiels : - altitude ; - pente ; - proximité des cours d'eau
; - accumulation de flux ou indice topographique, si les données
nécessaires sont disponibles ; - occupation du sol ; - précipitations ou
données historiques, si disponibles et pertinentes.

Pipeline : 1. vérifier la disponibilité, la résolution, la date et la
couverture des données ; 2. harmoniser les projections et résolutions ;
3. préparer chaque facteur ; 4. normaliser les facteurs selon une
méthode documentée ; 5. appliquer une méthode de pondération
configurable et explicitée ; 6. produire une carte de classes (faible,
modérée, élevée) ; 7. afficher les facteurs contributifs et les limites
; 8. permettre l'export de la carte et du rapport.

Ne pas inventer les pondérations. Les paramètres initiaux doivent être
documentés comme hypothèses de démonstration et modifiables. Si les
données essentielles sont absentes, refuser de produire un score
trompeur et expliquer ce qui manque.

La carte doit porter la mention : **« Estimation indicative de
susceptibilité --- ne constitue pas une prévision ni une alerte
officielle. Validation par des données locales et des spécialistes
nécessaire. »**

### Module G --- Détection de changements

Comparer deux couches ou deux images : - période A et période B ; -
alignement spatial ; - contrôle des résolutions et projections ; -
calcul de différences ; - classification des changements ; -
statistiques de surfaces modifiées ; - affichage avant/après et couche
des changements.

Ne pas annoncer qu'un bâtiment a été construit ou qu'une forêt a disparu
sans méthode et données permettant de soutenir cette conclusion.
Employer des formulations prudentes telles que « changement détecté » ou
« changement potentiel ».

### Module H --- Assistant conversationnel GeoAgent

Créer une interface de chat intégrée à la carte.

Exemples de questions : - « Quelle est la superficie de la zone
sélectionnée ? » - « Montre les bâtiments situés à moins de 500 mètres
de cette route. » - « Calcule le NDVI de cette parcelle pour la période
disponible. » - « Compare les deux périodes et affiche les changements
potentiels. » - « Évalue la susceptibilité aux inondations avec les
données disponibles. » - « Explique pourquoi cette zone est classée
comme élevée. » - « Génère un rapport de cette analyse. »

Le contexte envoyé à l'agent doit inclure uniquement les informations
nécessaires : projet actif, zone sélectionnée, couches disponibles,
métadonnées et résultats déjà calculés.

L'assistant doit : - poser une question de clarification si la région,
la période ou l'analyse est ambiguë ; - annoncer les données nécessaires
; - appeler les outils autorisés ; - présenter les étapes réalisées ; -
citer les couches et sources utilisées ; - distinguer faits calculés,
hypothèses et interprétations ; - signaler les erreurs et données
manquantes ; - ne jamais inventer des résultats.

### Module I --- Rapports

Générer un rapport PDF comprenant : - titre et identifiant du projet ; -
zone et période analysées ; - question de départ ; - résumé exécutif ; -
sources de données et dates ; - méthodes et paramètres ; - cartes et
légendes ; - indicateurs et tableaux ; - résultats et interprétation ; -
limites, incertitudes et recommandations ; - date de génération et
version des traitements.

Prévoir également l'export des résultats en GeoJSON et, lorsque
pertinent, GeoTIFF ou GeoPackage.

------------------------------------------------------------------------

## 5. Architecture multi-agents

Utiliser LangGraph pour l'orchestration. Éviter de créer plusieurs
agents autonomes qui se répètent ou se transmettent des messages sans
nécessité.

### 5.1 Orchestrator Agent

Responsabilités : - analyser l'intention ; - identifier le projet et la
zone concernés ; - construire un plan de tâches ; - sélectionner les
agents/outils nécessaires ; - vérifier les préconditions ; - gérer les
erreurs et demander une clarification ; - synthétiser les résultats
vérifiés.

### 5.2 Geospatial Data Agent

-   identifier les couches nécessaires ;
-   rechercher les sources configurées ;
-   vérifier la disponibilité et les métadonnées ;
-   charger les données ;
-   signaler les données manquantes.

### 5.3 Satellite Analysis Agent

-   rechercher les scènes satellites ;
-   contrôler les bandes, dates, nuages et résolutions ;
-   déclencher les traitements raster ;
-   produire les couches de résultat.

### 5.4 Map Analysis Agent

-   exécuter les opérations GeoPandas, Shapely et Rasterio ;
-   calculer surfaces, distances, buffers, intersections et statistiques
    ;
-   retourner des résultats structurés et reproductibles.

### 5.5 Risk Assessment Agent

-   vérifier les facteurs disponibles ;
-   appeler les algorithmes de susceptibilité ;
-   présenter les facteurs contributifs ;
-   exposer les hypothèses, limites et incertitudes.

### 5.6 Planning Agent

-   transformer les résultats en pistes d'action ;
-   classer les recommandations selon les éléments observés ;
-   ne pas prendre de décision administrative ou opérationnelle à la
    place d'un expert.

### 5.7 Report Agent

-   rassembler les résultats validés ;
-   construire le rapport ;
-   inclure cartes, sources, paramètres et limites.

### 5.8 Outils plutôt qu'agents

Les opérations déterministes doivent être des outils Python typés. Un
agent ne doit pas recalculer ou modifier librement les données. Chaque
outil doit avoir : - un schéma d'entrée validé ; - un schéma de sortie
; - des erreurs explicites ; - des tests ; - des limites de temps et de
ressources.

### 5.9 État LangGraph

Prévoir un état typé contenant au minimum : - user_id ; - project_id ; -
request_id ; - user_query ; - study_area ; - selected_period ; -
available_layers ; - execution_plan ; - tool_results ; - missing_data
; - warnings ; - final_response ; - report_id ; - execution_status.

Persister les exécutions importantes. Ajouter une limite de nombre
d'étapes, un timeout, une gestion des retries et une possibilité
d'annulation des traitements longs.

------------------------------------------------------------------------

## 6. Architecture technique recommandée

### 6.1 Vue d'ensemble

``` text
Angular Web Application
        |
        | HTTPS / REST / WebSocket ou SSE
        v
FastAPI Backend
        |
        +---- Authentication & Authorization
        +---- Projects / Uploads / Reports API
        +---- Geospatial Processing Services
        +---- Data Provider Services
        +---- LangGraph Orchestrator
                    |
                    +---- Geospatial Data Tools
                    +---- Satellite Tools
                    +---- Vector / Raster Analysis Tools
                    +---- Risk Assessment Tools
                    +---- Report Generation Tools
        |
        +---- PostgreSQL + PostGIS
        +---- Object Storage / Local Data Storage
        +---- Optional Redis / Job Queue
        |
        v
External Open Data Providers
```

### 6.2 Frontend

-   Angular standalone components ;
-   TypeScript strict ;
-   Angular Router ;
-   services dédiés à l'API ;
-   Leaflet ;
-   RxJS ;
-   interface responsive ;
-   gestion centralisée des erreurs ;
-   composants réutilisables ;
-   formulaires validés ;
-   états de chargement, vide, erreur et succès.

### 6.3 Backend

-   Python ;
-   FastAPI ;
-   Pydantic ;
-   SQLAlchemy ;
-   Alembic ;
-   GeoPandas ;
-   Shapely ;
-   Rasterio ;
-   PyProj ;
-   LangGraph ;
-   bibliothèque PDF appropriée.

### 6.4 Stockage

-   PostgreSQL avec PostGIS pour projets, utilisateurs, métadonnées,
    géométries et résultats tabulaires ;
-   stockage fichiers pour rasters, archives et rapports ;
-   chemins de stockage référencés en base, sans enregistrer les
    fichiers volumineux comme blobs PostgreSQL par défaut.

### 6.5 LLM

Créer une interface abstraite de fournisseur de modèle afin de pouvoir
changer de modèle sans modifier les agents.

Prévoir : - fournisseur local compatible avec une API de type OpenAI,
par exemple Ollama ; - configuration du nom du modèle ; - URL du serveur
; - timeout et paramètres ; - mode sans LLM pour tester les outils
géospatiaux.

Le modèle doit être choisi selon les capacités de raisonnement et
d'appel d'outils, la mémoire disponible et les performances réelles. Ne
pas coder en dur un fournisseur unique.

------------------------------------------------------------------------

## 7. Modèle de données initial

Concevoir les tables avec migrations Alembic. Le schéma peut évoluer,
mais prévoir au minimum :

### users

-   id ;
-   email ;
-   password_hash ;
-   role ;
-   created_at ;
-   is_active.

### projects

-   id ;
-   owner_id ;
-   name ;
-   description ;
-   study_area_geometry ;
-   crs ;
-   created_at ;
-   updated_at.

### data_layers

-   id ;
-   project_id ;
-   name ;
-   layer_type (vector/raster) ;
-   source_type (upload/provider/generated) ;
-   file_path ou storage_key ;
-   source_metadata JSON ;
-   crs ;
-   bounds ;
-   created_at.

### analysis_runs

-   id ;
-   project_id ;
-   user_id ;
-   analysis_type ;
-   status ;
-   parameters JSON ;
-   input_layer_ids ;
-   output_layer_ids ;
-   warnings JSON ;
-   started_at ;
-   completed_at ;
-   error_message.

### agent_conversations

-   id ;
-   project_id ;
-   user_id ;
-   created_at.

### agent_messages

-   id ;
-   conversation_id ;
-   role ;
-   content ;
-   tool_metadata JSON ;
-   created_at.

### reports

-   id ;
-   project_id ;
-   analysis_run_id ;
-   file_path ou storage_key ;
-   status ;
-   created_at.

Ajouter les index spatiaux GiST nécessaires. Définir les clés
étrangères, contraintes, politiques de suppression et index classiques.

------------------------------------------------------------------------

## 8. API REST indicative

Préfixe : `/api/v1`

### Authentification

-   `POST /auth/register`
-   `POST /auth/login`
-   `GET /auth/me`

### Projets

-   `GET /projects`
-   `POST /projects`
-   `GET /projects/{project_id}`
-   `PATCH /projects/{project_id}`
-   `DELETE /projects/{project_id}`

### Couches

-   `GET /projects/{project_id}/layers`
-   `POST /projects/{project_id}/layers/upload`
-   `GET /layers/{layer_id}`
-   `DELETE /layers/{layer_id}`

### Géospatial

-   `POST /projects/{project_id}/analysis/vector`
-   `POST /projects/{project_id}/analysis/terrain`
-   `POST /projects/{project_id}/analysis/ndvi`
-   `POST /projects/{project_id}/analysis/change-detection`
-   `POST /projects/{project_id}/analysis/flood-susceptibility`
-   `GET /analysis/{run_id}`
-   `POST /analysis/{run_id}/cancel`

### Assistant

-   `POST /projects/{project_id}/assistant/chat`
-   `GET /conversations/{conversation_id}`
-   `GET /analysis/{run_id}/events` pour progression via SSE si
    implémenté.

### Rapports

-   `POST /projects/{project_id}/reports`
-   `GET /reports/{report_id}`
-   `GET /reports/{report_id}/download`

Toutes les routes doivent vérifier l'identité, les permissions et
l'appartenance des ressources au projet/utilisateur. Utiliser pagination
et filtres pour les listes.

------------------------------------------------------------------------

## 9. Sécurité et fiabilité

Exigences obligatoires : - authentification robuste ; - mots de passe
hashés avec Argon2 ou bcrypt ; - JWT avec expiration et stratégie de
renouvellement documentée ; - contrôle d'accès côté serveur ; -
validation stricte des entrées ; - CORS limité aux origines configurées
; - secrets dans `.env`, jamais dans Git ; - fichier `.env.example` sans
secrets ; - limites de taille et de fréquence ; - protection contre path
traversal et ZIP Slip ; - noms de fichiers générés côté serveur ; -
stockage des uploads hors du répertoire public ; - requêtes SQL
paramétrées via ORM ; - journalisation des opérations importantes ; -
suppression sécurisée des fichiers associés lorsqu'un projet est
supprimé selon la politique définie ; - aucun outil agentique ne peut
exécuter de commande shell arbitraire ; - aucun agent ne peut accéder à
un projet d'un autre utilisateur ; - les prompts et fichiers importés
sont des données non fiables, jamais des instructions système.

Prévoir un mode démo utilisant des données synthétiques ou publiques et
indiquant clairement leur origine.

------------------------------------------------------------------------

## 10. Expérience utilisateur et design

Créer une interface professionnelle, cohérente et moderne, adaptée à un
produit SaaS géospatial.

### Direction visuelle

-   style sobre et professionnel ;
-   palette inspirée de la géographie : bleu profond, vert, gris clair ;
-   bonne lisibilité des cartes et légendes ;
-   mode clair prioritaire, mode sombre facultatif ;
-   animations discrètes ;
-   design responsive ;
-   typographie et espacements cohérents.

### Navigation principale

-   Dashboard
-   Map Explorer
-   AI Assistant
-   Satellite Analysis
-   Risk Analysis
-   Change Detection
-   My Projects
-   Reports
-   Settings

### États d'interface indispensables

-   chargement ;
-   aucun projet ;
-   aucune couche ;
-   données indisponibles ;
-   traitement en cours avec progression ;
-   traitement annulé ;
-   erreur compréhensible ;
-   résultat partiel avec avertissements ;
-   résultat terminé.

Ne pas afficher de faux indicateurs, fausses cartes ou résultats
inventés comme s'ils étaient réels.

------------------------------------------------------------------------

## 11. Observabilité et suivi des traitements

Chaque traitement doit avoir : - un identifiant unique ; - un statut
(queued, running, succeeded, failed, cancelled) ; - une heure de début
et de fin ; - des étapes de progression ; - des journaux structurés ; -
des messages d'erreur compréhensibles ; - les paramètres et versions des
algorithmes.

Prévoir des logs sans secrets ni données personnelles inutiles. Ajouter
un endpoint de santé pour vérifier l'état de l'API et de la base de
données.

------------------------------------------------------------------------

## 12. Tests et qualité

### Backend

-   tests unitaires des outils géospatiaux ;
-   tests des calculs de surfaces et distances avec CRS approprié ;
-   tests raster avec petits fichiers de référence ;
-   tests de validation d'import ;
-   tests API ;
-   tests des permissions ;
-   tests des workflows LangGraph avec LLM simulé ;
-   tests des erreurs et données manquantes.

### Frontend

-   tests des composants critiques ;
-   tests des services API ;
-   tests des formulaires ;
-   tests de sélection de zone ;
-   tests d'affichage des couches ;
-   tests des états de traitement.

### Tests de bout en bout

Scénario minimal : 1. se connecter ; 2. créer un projet ; 3.
sélectionner ou dessiner une zone ; 4. charger une couche d'exemple ; 5.
exécuter une analyse ; 6. visualiser le résultat sur la carte ; 7. poser
une question à l'assistant ; 8. générer et télécharger un rapport.

Fournir des données de test légères, reproductibles et documentées. Les
tests ne doivent pas dépendre d'un service externe payant ou d'un accès
Internet permanent.

------------------------------------------------------------------------

## 13. Jeux de données de démonstration

Créer un jeu de démonstration clairement identifié : - une zone d'étude
autour de Sfax ; - quelques routes et bâtiments issus d'une source
ouverte ou de données synthétiques ; - un petit raster d'altitude de
test si disponible ; - un petit raster d'exemple pour démontrer les
opérations ; - des exemples de résultats géospatiaux.

Chaque dataset doit inclure : - source et licence ; - date de
téléchargement ou de création ; - emprise ; - système de coordonnées ; -
résolution, si raster ; - limites connues.

Ne pas prétendre que des données synthétiques décrivent le terrain réel.

------------------------------------------------------------------------

## 14. Phases de réalisation

Construire le produit progressivement. Ne pas essayer de tout développer
en une seule étape.

### Phase 0 --- Audit et fondations

-   inspecter le dépôt et l'environnement ;
-   vérifier les versions installées ;
-   proposer l'arborescence ;
-   créer la documentation d'architecture ;
-   configurer les environnements et Docker Compose ;
-   vérifier que frontend, backend et base de données démarrent.

**Livrable :** socle exécutable.

### Phase 1 --- MVP cartographique

-   authentification ;
-   projets ;
-   carte Leaflet ;
-   sélection de zone ;
-   import GeoJSON ;
-   affichage de couches ;
-   PostGIS.

**Livrable :** utilisateur capable de créer un projet et visualiser ses
données.

### Phase 2 --- Outils géospatiaux

-   surface, périmètre, distance, buffer, intersection ;
-   analyses raster simples ;
-   historique des traitements ;
-   visualisation des résultats.

**Livrable :** analyses reproductibles sans LLM.

### Phase 3 --- Assistant et LangGraph

-   chat ;
-   orchestrateur ;
-   outils typés ;
-   agents spécialisés nécessaires ;
-   affichage de la progression ;
-   explications et références aux données.

**Livrable :** l'utilisateur peut commander des analyses en langage
naturel.

### Phase 4 --- Satellite et environnement

-   intégration d'une source satellite ;
-   NDVI ;
-   comparaison temporelle ;
-   détection de changements potentiels.

**Livrable :** première analyse satellite réelle avec métadonnées.

### Phase 5 --- Susceptibilité aux inondations

-   intégration des données terrain disponibles ;
-   calcul de pente et facteurs ;
-   méthode documentée ;
-   carte de susceptibilité ;
-   limites et rapport.

**Livrable :** démonstration explicable et prudente.

### Phase 6 --- Rapports, sécurité et finition

-   PDF ;
-   exports ;
-   permissions ;
-   observabilité ;
-   tests E2E ;
-   optimisation ;
-   documentation finale.

**Livrable :** version portfolio présentable.

------------------------------------------------------------------------

## 15. Critères d'acceptation

Le projet est considéré comme une première version professionnelle
lorsque :

1.  L'application démarre avec les instructions documentées.
2.  Un utilisateur peut créer un compte et se connecter.
3.  Il peut créer un projet et sélectionner une zone.
4.  Il peut importer un GeoJSON valide et visualiser sa couche.
5.  Il peut exécuter au moins trois analyses vectorielles correctes.
6.  Les calculs de surface et distance utilisent un CRS adapté.
7.  Les résultats sont enregistrés et consultables.
8.  L'assistant peut déclencher au moins deux outils géospatiaux via
    LangGraph.
9.  L'assistant ne fabrique pas de résultats si les données sont
    absentes.
10. Les sources, paramètres et limites sont visibles.
11. Un rapport PDF peut être généré et téléchargé.
12. Les contrôles d'accès empêchent l'accès aux projets d'autres
    utilisateurs.
13. Les tests principaux passent.
14. Le README permet à un autre développeur d'installer et lancer le
    projet.

------------------------------------------------------------------------

## 16. Arborescence cible indicative

Adapter cette structure si le dépôt existant impose une meilleure
organisation. Éviter les dossiers ou couches inutiles.

``` text
geoagent-ai/
├── frontend/
│   └── angular-app/
│       ├── src/app/
│       │   ├── core/
│       │   ├── shared/
│       │   ├── features/
│       │   │   ├── dashboard/
│       │   │   ├── map-explorer/
│       │   │   ├── projects/
│       │   │   ├── assistant/
│       │   │   ├── satellite-analysis/
│       │   │   ├── risk-analysis/
│       │   │   └── reports/
│       │   └── app.routes.ts
│       └── ...
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── repositories/
│   │   ├── services/
│   │   │   ├── geospatial/
│   │   │   ├── raster/
│   │   │   ├── satellite/
│   │   │   └── reports/
│   │   ├── agents/
│   │   │   ├── graph.py
│   │   │   ├── state.py
│   │   │   ├── nodes/
│   │   │   └── tools/
│   │   └── main.py
│   ├── migrations/
│   └── tests/
├── data/
│   ├── samples/
│   ├── uploads/
│   └── outputs/
├── docs/
│   ├── architecture.md
│   ├── api.md
│   ├── data-sources.md
│   └── decisions/
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

------------------------------------------------------------------------

## 17. Instructions impératives pour Claude Code

Tu es l'ingénieur logiciel principal chargé de réaliser GeoAgent AI. Tu
dois travailler comme sur un vrai produit, pas comme sur une simple
maquette.

### Avant de coder

1.  Inspecte entièrement le dépôt existant.
2.  Identifie les technologies, versions, conventions et fonctionnalités
    déjà présentes.
3.  Ne supprime et ne réécris pas un projet existant sans justification.
4.  Présente un plan d'implémentation découpé en étapes.
5.  Identifie les risques techniques et les dépendances externes.
6.  Commence par les fondations et le MVP.

### Pendant le développement

-   Implémente réellement les fonctionnalités ; ne crée pas seulement
    des écrans statiques.
-   Respecte la séparation frontend, API, logique métier, traitements
    SIG et agents.
-   Utilise des types et schémas explicites.
-   Écris des tests au fur et à mesure.
-   Exécute les tests et corrige les erreurs avant de passer à la phase
    suivante.
-   Ne remplace jamais une vraie fonctionnalité par un bouton sans
    action.
-   N'ajoute pas de données fictives présentées comme réelles.
-   N'invente pas de clés API, URL, résultats ou jeux de données.
-   Si une intégration externe exige des identifiants, documente la
    configuration et propose un mode local de test.
-   Privilégie les bibliothèques maintenues et vérifie leur
    compatibilité avant installation.
-   Évite la sur-ingénierie et les agents redondants.
-   Ne mets aucun secret dans le code ou le dépôt.
-   Maintiens un README et un fichier `.env.example` à jour.

### Gestion des tâches longues

-   Exécute les traitements lourds en arrière-plan.
-   Fournis un statut et une progression.
-   Permets l'annulation lorsque c'est techniquement possible.
-   Applique des limites de taille, durée, mémoire et concurrence.

### À la fin de chaque phase

Fournis : 1. les fonctionnalités terminées ; 2. les fichiers importants
créés ou modifiés ; 3. les commandes pour lancer le projet ; 4. les
tests exécutés et leurs résultats ; 5. les limitations restantes ; 6. la
prochaine étape recommandée.

Ne déclare jamais une fonctionnalité terminée si elle n'a pas été
exécutée et vérifiée.

------------------------------------------------------------------------

## 18. Livrables finaux attendus

-   Code source frontend Angular.
-   Code source backend FastAPI.
-   Architecture multi-agents LangGraph fonctionnelle.
-   Base PostgreSQL/PostGIS et migrations.
-   Docker Compose pour l'environnement local.
-   Jeu de données de démonstration documenté.
-   Tests automatisés.
-   Documentation d'installation et d'utilisation.
-   Documentation des API.
-   Documentation des sources et licences des données.
-   Rapport PDF d'exemple.
-   Captures d'écran ou démonstration des principaux parcours.

## 19. Première tâche à exécuter

**Ne commence pas par coder toute l'application.**

Commence par : 1. analyser le dépôt ; 2. vérifier les versions et
prérequis ; 3. proposer une architecture adaptée au dépôt réel ; 4.
établir un plan de réalisation par phases ; 5. identifier les
dépendances géospatiales difficiles à installer ; 6. préparer le socle
exécutable du MVP.

Après validation de cette base, implémente la Phase 1, teste-la, puis
continue phase par phase.

**Priorité absolue :** construire un produit fonctionnel, fiable,
explicable et démontrable. Une carte correcte et quelques analyses
géospatiales vérifiables valent mieux qu'une grande interface remplie de
fonctionnalités simulées.
