import { DecimalPipe } from '@angular/common';
import { Component, OnDestroy, computed, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/http';
import { AnalysisRun } from '../../core/models';
import { ProjectContextService } from '../../core/project-context.service';
import { GeoMapComponent } from '../../shared/geo-map.component';
import { ToastService } from '../../shared/toast';
import { ClassTableComponent, RunCardComponent, StateComponent } from '../../shared/ui';

@Component({
  selector: 'app-risk',
  imports: [FormsModule, DecimalPipe, RouterLink, GeoMapComponent, RunCardComponent, ClassTableComponent, StateComponent],
  template: `
    <div class="page">
      <div class="page-head">
        <div><h1>Susceptibilité indicative aux inondations</h1>
          <p>Analyse multicritère pondérée : altitude, pente, distance aux cours d'eau. Méthode documentée, paramètres modifiables.</p></div>
      </div>
      <div class="disclaimer">
        Estimation indicative de susceptibilité — ne constitue pas une prévision ni une alerte officielle.
        Validation par des données locales et des spécialistes nécessaire.
      </div>
      @if (!ctx.active()) {
        <app-state title="Aucun projet actif"><a class="btn sm primary" routerLink="/projects">Mes projets</a></app-state>
      } @else {
        <div class="layout">
          <div class="col">
            <form class="card form" (ngSubmit)="run()">
              <h2>Données d'entrée</h2>
              @if (!ctx.hasZone()) { <div class="alert warn">Aucune zone d'étude : dessinez-la dans Map Explorer.</div> }
              <label>MNT (obligatoire)
                <select [(ngModel)]="dem" name="dem" required>
                  <option value="">— choisir —</option>
                  @for (l of rasters(); track l.id) { <option [value]="l.id">{{ l.name }}</option> }
                </select>
              </label>
              @if (!rasters().length) { <div class="alert error">Aucun raster d'altitude : sans MNT, l'analyse est refusée.</div> }
              <label>Cours d'eau (recommandé)
                <select [(ngModel)]="water" name="water">
                  <option value="">— aucun (confiance réduite) —</option>
                  @for (l of waters(); track l.id) { <option [value]="l.id">{{ l.name }}</option> }
                </select>
              </label>
              <h3>Pondérations (hypothèses de démonstration)</h3>
              <div class="weights">
                <label>Altitude <input type="number" step="0.05" min="0" max="1" [(ngModel)]="wElev" name="we" /></label>
                <label>Pente <input type="number" step="0.05" min="0" max="1" [(ngModel)]="wSlope" name="ws" /></label>
                <label>Distance à l'eau <input type="number" step="0.05" min="0" max="1" [(ngModel)]="wWater" name="ww" /></label>
              </div>
              <p class="muted">Renormalisées sur les facteurs disponibles. Seuils des classes :</p>
              <div class="weights">
                <label>Faible / modérée <input type="number" step="0.05" min="0.05" max="0.95" [(ngModel)]="t1" name="t1" /></label>
                <label>Modérée / élevée <input type="number" step="0.05" min="0.05" max="0.95" [(ngModel)]="t2" name="t2" /></label>
              </div>
              @if (t1 >= t2) { <span class="field-err">Le premier seuil doit être inférieur au second.</span> }
              <button class="btn primary" [disabled]="!dem || !ctx.hasZone() || t1 >= t2">Calculer la carte</button>
            </form>
            @if (current(); as r) {
              <app-run-card [run]="r" (cancel)="cancel($event)">
                @if (r.result['class_areas']) {
                  <app-class-table [classes]="r.result['class_areas']" />
                  <h3>Facteurs dominants (classe élevée)</h3>
                  <table class="table">
                    <thead><tr><th>Facteur</th><th>Poids</th><th>Contribution</th></tr></thead>
                    <tbody>
                      @for (d of r.result['high_class_drivers']; track d.factor) {
                        <tr><td>{{ d.label }}</td><td>{{ d.weight | number: '1.2-2' }}</td><td>{{ d.weighted_contribution | number: '1.3-3' }}</td></tr>
                      }
                    </tbody>
                  </table>
                  <h3>Limites</h3>
                  <ul class="lim">@for (l of r.result['limitations']; track $index) { <li>{{ l }}</li> }</ul>
                  <p class="muted">Confiance : {{ r.result['confidence'] }} · CRS {{ r.result['metric_crs'] }} ·
                    résolution {{ r.result['resolution_m']?.[0] | number: '1.0-1' }} m</p>
                  <button class="btn success sm" (click)="report(r)">Générer le rapport PDF</button>
                }
              </app-run-card>
            }
          </div>
          <div class="mapbox card">
            <app-geo-map [zone]="ctx.active()?.study_area ?? null" [layers]="ctx.layers()" [visibleIds]="mapIds()" />
          </div>
        </div>
      }
    </div>
  `,
  styleUrl: '../analysis-page.scss',
})
export class RiskComponent implements OnDestroy {
  private api = inject(ApiService);
  ctx = inject(ProjectContextService);
  private toast = inject(ToastService);

  rasters = computed(() => this.ctx.layers().filter((l) => l.layer_type === 'raster' && l.role === 'dem'));
  waters = computed(() => this.ctx.layers().filter((l) => l.layer_type === 'vector' && l.role === 'water'));
  current = signal<AnalysisRun | null>(null);
  mapIds = computed(() => {
    const r = this.current();
    const ids = new Set<string>(this.water ? [this.water] : []);
    if (r?.status === 'succeeded' && r.output_layer_ids[0]) ids.add(r.output_layer_ids[0]);
    return ids;
  });
  dem = '';
  water = '';
  wElev = 0.35;
  wSlope = 0.3;
  wWater = 0.35;
  t1 = 0.4;
  t2 = 0.65;
  private sub?: Subscription;

  constructor() {
    effect(() => {
      const d = this.rasters()[0];
      const w = this.waters()[0];
      if (d && !this.dem) this.dem = d.id;
      if (w && !this.water) this.water = w.id;
    });
    effect(() => {
      const pid = this.ctx.activeId();
      if (!pid) return;
      this.api.runs(pid, { type: 'flood-susceptibility', size: 1 }).subscribe((p) => {
        if (p.items[0] && !this.current()) this.current.set(p.items[0]);
      });
    });
  }

  ngOnDestroy(): void {
    this.sub?.unsubscribe();
  }

  run(): void {
    const pid = this.ctx.activeId();
    if (!pid) return;
    this.api.startAnalysis(pid, 'flood-susceptibility', {
      dem_layer_id: this.dem, water_layer_id: this.water || null,
      weights: { elevation: this.wElev, slope: this.wSlope, distance_to_water: this.wWater },
      thresholds: [this.t1, this.t2],
    }).subscribe({
      next: (r) => {
        this.current.set(r);
        this.sub?.unsubscribe();
        this.sub = this.ctx.track(r.id).subscribe((x) => this.current.set(x));
      },
      error: (e) => this.toast.error(errorMessage(e)),
    });
  }

  cancel(id: string): void {
    this.api.cancelRun(id).subscribe((r) => this.current.set(r));
  }

  report(r: AnalysisRun): void {
    this.api.createReport(r.project_id, { analysis_run_id: r.id, question: 'Susceptibilité indicative aux inondations' })
      .subscribe({
        next: (rep) => {
          this.toast.success('Rapport généré.');
          this.api.download(`/api/v1/reports/${rep.id}/download`, `geoagent-rapport-${rep.id.slice(0, 8)}.pdf`);
        },
        error: (e) => this.toast.error(errorMessage(e)),
      });
  }
}
