import { Component, inject, OnInit, signal } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { AuthService } from '../core/auth.service';
import { ProjectContextService } from '../core/project-context.service';

interface NavItem {
  path: string;
  label: string;
  icon: string;
}

@Component({
  selector: 'app-shell',
  imports: [RouterOutlet, RouterLink, RouterLinkActive],
  template: `
    <div class="shell" [class.collapsed]="collapsed()">
      <aside class="side">
        <a class="brand" routerLink="/dashboard">
          <span class="logo" aria-hidden="true">◈</span>
          <span class="name">GeoAgent <b>AI</b></span>
        </a>
        <nav aria-label="Navigation principale">
          @for (item of nav; track item.path) {
            <a [routerLink]="item.path" routerLinkActive="active" [title]="item.label">
              <span class="ico" aria-hidden="true">{{ item.icon }}</span><span class="lbl">{{ item.label }}</span>
            </a>
          }
        </nav>
        <button class="collapse" (click)="collapsed.set(!collapsed())" [attr.aria-label]="collapsed() ? 'Déplier le menu' : 'Replier le menu'">
          {{ collapsed() ? '»' : '«' }}
        </button>
      </aside>
      <div class="main">
        <header class="top">
          <label class="project-picker">
            <span>Projet actif</span>
            <select [value]="ctx.activeId() ?? ''" (change)="ctx.selectById($any($event.target).value)" aria-label="Projet actif">
              @if (!ctx.projects().length) { <option value="">Aucun projet</option> }
              @for (p of ctx.projects(); track p.id) {
                <option [value]="p.id">{{ p.name }}{{ p.is_demo ? ' (démo)' : '' }}</option>
              }
            </select>
          </label>
          @if (ctx.active()?.is_demo) {
            <span class="chip demo" title="Les couches de ce projet sont synthétiques">Données de démonstration synthétiques</span>
          }
          <div class="spacer"></div>
          <span class="user">{{ auth.user()?.full_name || auth.user()?.email }}</span>
          @if (auth.isAdmin()) { <span class="chip">admin</span> }
          <button class="btn ghost sm" (click)="auth.logout()">Déconnexion</button>
        </header>
        <main class="content"><router-outlet /></main>
      </div>
    </div>
  `,
  styleUrl: './shell.component.scss',
})
export class ShellComponent implements OnInit {
  auth = inject(AuthService);
  ctx = inject(ProjectContextService);
  collapsed = signal(false);

  nav: NavItem[] = [
    { path: '/dashboard', label: 'Dashboard', icon: '▦' },
    { path: '/map', label: 'Map Explorer', icon: '🗺' },
    { path: '/assistant', label: 'AI Assistant', icon: '✦' },
    { path: '/satellite', label: 'Satellite Analysis', icon: '🛰' },
    { path: '/risk', label: 'Risk Analysis', icon: '≋' },
    { path: '/change', label: 'Change Detection', icon: '⇄' },
    { path: '/projects', label: 'My Projects', icon: '▤' },
    { path: '/reports', label: 'Reports', icon: '⎙' },
    { path: '/settings', label: 'Settings', icon: '⚙' },
  ];

  ngOnInit(): void {
    this.ctx.loadProjects();
  }
}
