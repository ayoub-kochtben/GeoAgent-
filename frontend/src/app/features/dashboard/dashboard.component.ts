import { DatePipe, DecimalPipe, PercentPipe } from '@angular/common';
import { Component, OnDestroy, OnInit, inject, signal } from '@angular/core';
import { Router, RouterLink } from '@angular/router';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/http';
import { STATUS_LABELS } from '../../core/models';
import { ProjectContextService } from '../../core/project-context.service';
import { ToastService } from '../../shared/toast';
import { StateComponent } from '../../shared/ui';

@Component({
  selector: 'app-dashboard',
  imports: [RouterLink, DatePipe, DecimalPipe, PercentPipe, StateComponent],
  template: `
    <div class="page">
      <div class="page-head">
        <div><h1>Tableau de bord</h1><p>Vue d'ensemble de vos projets, analyses et services.</p></div>
        <div class="actions">
          <a class="btn ghost" routerLink="/assistant">✦ Assistant</a>
          <a class="btn primary" routerLink="/map">Ouvrir la carte</a>
        </div>
      </div>

      @if (error()) {
        <app-state kind="error" title="Tableau de bord indisponible" [text]="error()!" />
      } @else if (!data()) {
        <app-state kind="loading" title="Chargement des statistiques…" />
      } @else {
        @let d = data();
        <div class="grid cols-4 stats">
          <div class="card stat"><span>Projets</span><strong>{{ d.counts.projects }}</strong></div>
          <div class="card stat"><span>Couches</span><strong>{{ d.counts.layers }}</strong></div>
          <div class="card stat"><span>Analyses exécutées</span><strong>{{ d.counts.analyses }}</strong></div>
          <div class="card stat"><span>Rapports</span><strong>{{ d.counts.reports }}</strong></div>
        </div>

        @for (a of d.alerts; track $index) {
          <div class="alert" [class.warn]="a.level === 'warning'" [class.info]="a.level === 'info'">{{ a.message }}</div>
        }

        @if (!d.counts.projects) {
          <div class="card onboarding">
            <h2>Bienvenue sur GeoAgent AI</h2>
            <p class="muted">Créez votre premier projet ou chargez la démonstration autour de Sfax (données synthétiques).</p>
            <div class="row">
              <button class="btn primary" (click)="loadDemo()" [disabled]="demoBusy()">
                {{ demoBusy() ? 'Création…' : 'Charger le projet de démonstration' }}
              </button>
              <a class="btn ghost" routerLink="/projects">Créer un projet</a>
            </div>
          </div>
        }

        <div class="grid cols-2">
          <section class="card">
            <h2>Traitements en cours</h2>
            @if (d.active_runs.length) {
              @for (r of d.active_runs; track r.id) {
                <div class="run-line"><span class="badge running">{{ label(r.status) }}</span> {{ r.title }}
                  <span class="muted">{{ r.progress | percent }}</span></div>
              }
            } @else { <p class="muted">Aucun traitement en cours.</p> }
            <h2 class="mt">Dernières analyses</h2>
            @if (d.recent_runs.length) {
              <table class="table">
                <tbody>
                  @for (r of d.recent_runs; track r.id) {
                    <tr><td><span class="badge" [class]="r.status">{{ label(r.status) }}</span></td><td>{{ r.title }}</td>
                      <td class="muted">{{ r.created_at | date: 'dd/MM HH:mm' }}</td></tr>
                  }
                </tbody>
              </table>
            } @else { <p class="muted">Aucune analyse pour l'instant.</p> }
          </section>

          <section class="card">
            <h2>Zones d'étude récentes</h2>
            @if (d.recent_projects.length) {
              @for (p of d.recent_projects; track p.id) {
                <button class="proj" (click)="open(p)">
                  <div><strong>{{ p.name }}</strong>
                    @if (p.is_demo) { <span class="chip demo">démo synthétique</span> }
                    <div class="muted">{{ p.layer_count }} couche(s) · {{ p.run_count }} analyse(s)</div>
                  </div>
                  <span class="area">{{ p.study_area_km2 !== null ? (p.study_area_km2 | number: '1.1-1') + ' km²' : 'pas de zone' }}</span>
                </button>
              }
            } @else { <p class="muted">Aucun projet.</p> }
            <h2 class="mt">Services</h2>
            <div class="services">
              <div><span class="dot" [class.ok]="d.services.llm.ok"></span> Assistant : {{ d.services.llm.mode }}
                @if (d.services.llm.model) { <span class="muted">({{ d.services.llm.model }})</span> }</div>
              <div><span class="dot" [class.ok]="d.services.satellite.enabled"></span> Source satellite Sentinel-2 (STAC)
                {{ d.services.satellite.enabled ? 'activée' : 'désactivée' }}</div>
            </div>
          </section>
        </div>
      }
    </div>
  `,
  styles: `
    .stats { margin-bottom: 16px; }
    .stat span { color: var(--text-2); font-size: 13px; } .stat strong { display: block; font-size: 30px; margin-top: 4px; color: var(--navy-700); }
    .alert { margin-bottom: 12px; }
    .onboarding { margin-bottom: 16px; background: linear-gradient(120deg, #eaf2fc, #e8f6ee); }
    .mt { margin-top: 22px; }
    .run-line { display: flex; gap: 10px; align-items: center; padding: 6px 0; font-size: 14px; }
    .proj { display: flex; justify-content: space-between; align-items: center; width: 100%; text-align: left; border: 0;
      background: var(--surface-2); border-radius: 10px; padding: 10px 12px; margin-bottom: 8px; cursor: pointer; font: inherit; }
    .proj:hover { background: #e3e9f0; }
    .area { font-weight: 600; color: var(--navy-700); white-space: nowrap; }
    .chip.demo { background: var(--amber-50); color: var(--amber-700); margin-left: 6px; }
    .services div { display: flex; gap: 8px; align-items: center; font-size: 14px; margin: 6px 0; }
    .dot { width: 9px; height: 9px; border-radius: 50%; background: #e0a100; } .dot.ok { background: var(--green-600); }
  `,
})
export class DashboardComponent implements OnInit, OnDestroy {
  private api = inject(ApiService);
  private ctx = inject(ProjectContextService);
  private router = inject(Router);
  private toast = inject(ToastService);
  data = signal<any | null>(null);
  error = signal<string | null>(null);
  demoBusy = signal(false);
  private timer?: ReturnType<typeof setInterval>;

  ngOnInit(): void {
    this.load();
    this.timer = setInterval(() => this.data()?.active_runs?.length && this.load(), 3000);
  }

  ngOnDestroy(): void {
    clearInterval(this.timer);
  }

  load(): void {
    this.api.dashboard().subscribe({ next: (d) => this.data.set(d), error: (e) => this.error.set(errorMessage(e)) });
  }

  label(s: keyof typeof STATUS_LABELS): string {
    return STATUS_LABELS[s] ?? s;
  }

  open(p: any): void {
    this.ctx.selectById(p.id);
    this.router.navigate(['/map']);
  }

  loadDemo(): void {
    this.demoBusy.set(true);
    this.api.demoProject().subscribe({
      next: (p) => {
        this.toast.success('Projet de démonstration créé (données synthétiques).');
        this.ctx.projects.update((all) => [p, ...all]);
        this.ctx.select(p);
        this.router.navigate(['/map']);
      },
      error: (e) => {
        this.toast.error(errorMessage(e));
        this.demoBusy.set(false);
      },
    });
  }
}
