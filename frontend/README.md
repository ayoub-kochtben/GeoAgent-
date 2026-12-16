# GeoAgent AI — frontend

Angular 21 (composants standalone, signals, TypeScript strict), Leaflet 1.9 + Leaflet-Geoman pour le dessin.

```bash
npm install
API_URL=http://localhost:8002 npm start   # proxy /api -> backend (proxy.conf.js)
npx ng test --watch=false                 # tests Vitest
npx ng build                              # build de production (dist/frontend/browser)
```

Structure : `core/` (auth, intercepteur, API, contexte projet), `shared/` (carte, états UI, suivi des traitements),
`layout/` (navigation), `features/` (une page par module). Voir le README racine.
