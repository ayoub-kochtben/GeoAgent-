import { Routes } from '@angular/router';
import { authGuard } from './core/http';
import { AuthPageComponent } from './features/auth/auth-page.component';
import { ShellComponent } from './layout/shell.component';

export const routes: Routes = [
  { path: 'login', component: AuthPageComponent, data: { mode: 'login' }, title: 'Connexion — GeoAgent AI' },
  { path: 'register', component: AuthPageComponent, data: { mode: 'register' }, title: 'Inscription — GeoAgent AI' },
  {
    path: '',
    component: ShellComponent,
    canActivate: [authGuard],
    children: [
      { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
      { path: 'dashboard', title: 'Dashboard — GeoAgent AI',
        loadComponent: () => import('./features/dashboard/dashboard.component').then((m) => m.DashboardComponent) },
      { path: 'map', title: 'Map Explorer — GeoAgent AI',
        loadComponent: () => import('./features/map-explorer/map-explorer.component').then((m) => m.MapExplorerComponent) },
      { path: 'assistant', title: 'AI Assistant — GeoAgent AI',
        loadComponent: () => import('./features/assistant/assistant-page.component').then((m) => m.AssistantPageComponent) },
      { path: 'satellite', title: 'Satellite Analysis — GeoAgent AI',
        loadComponent: () => import('./features/satellite-analysis/satellite.component').then((m) => m.SatelliteComponent) },
      { path: 'risk', title: 'Risk Analysis — GeoAgent AI',
        loadComponent: () => import('./features/risk-analysis/risk.component').then((m) => m.RiskComponent) },
      { path: 'change', title: 'Change Detection — GeoAgent AI',
        loadComponent: () => import('./features/change-detection/change.component').then((m) => m.ChangeComponent) },
      { path: 'projects', title: 'Projets — GeoAgent AI',
        loadComponent: () => import('./features/projects/projects.component').then((m) => m.ProjectsComponent) },
      { path: 'reports', title: 'Rapports — GeoAgent AI',
        loadComponent: () => import('./features/reports/reports.component').then((m) => m.ReportsComponent) },
      { path: 'settings', title: 'Paramètres — GeoAgent AI',
        loadComponent: () => import('./features/settings/settings.component').then((m) => m.SettingsComponent) },
    ],
  },
  { path: '**', redirectTo: '' },
];
