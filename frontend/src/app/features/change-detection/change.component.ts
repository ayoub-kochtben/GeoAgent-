import { DecimalPipe } from '@angular/common';
import { Component, OnDestroy, computed, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/http';
import { AnalysisRun, Layer } from '../../core/models';
import { ProjectContextService } from '../../core/project-context.service';
import { GeoMapComponent } from '../../shared/geo-map.component';
import { ToastService } from '../../shared/toast';
import { ClassTableComponent, RunCardComponent, StateComponent } from '../../shared/ui';

@Component({
  selector: 'app-change',
  imports: [FormsModule, DecimalPipe, RouterLink, GeoMapComponent, RunCardComponent, ClassTableComponent, StateComponent],
  template: `
    <div class="page">
      <div class="page-head">
        <div><h1>Détection de changements</h1>
          <p>Comparaison de deux périodes : alignement spatial, contrôle des résolutions, différence et classification par seuil.</p></div>
      </div>
      <div class="alert info">Les résultats sont des <b>changements potentiels</b> : ils ne permettent pas, seuls, de conclure
        à une construction, une déforestation ou une cause précise.</div>
      @if (!ctx.active()) {
        <app-state title="Aucun projet actif"><a class="btn sm primary" routerLink="/projects">Mes projets</a></app-state>
      } @else {
        <div class="layout">
          <div class="col">
            <form class="card form" (ngSubmit)="run()">
              <h2>Périodes</h2>
              @if (rasters().length < 2) {
                <div class="alert error">Deux rasters de dates différentes sont nécessaires (actuellement {{ rasters().length }}).</div>
              }
              <label>Méthode
                <select [(ngModel)]="mode" name="mode">
                  <option value="ndvi">Différence de NDVI (bandes rouge + PIR)</option>
                  <option value="band">Différence d'une bande</option>
                </select>
              </label>
              <label>Période A (référence)
                <select [(ngModel)]="a" name="a">
                  @for (l of rasters(); track l.id) { <option [value]="l.id">{{ label(l) }}</option> }
                </select>
              </label>
              <label>Période B (comparaison)
                <select [(ngModel)]="b" name="b">
                  @for (l of rasters(); track l.id) { <option [value]="l.id">{{ label(l) }}</option> }
                </select>
              </label>
              <div class="weights">
                <label>Seuil |B − A| <input type="number" step="0.01" min="0.01" [(ngModel)]="threshold" name="t" /></label>
                @if (mode === 'band') { <label>Bande <input type="number" min="1" [(ngModel)]="band" name="band" /></label> }
              </div>
              @if (a && a === b) { <span class="field-err">Choisissez deux couches différentes.</span> }
              <button class="btn primary" [disabled]="!a || !b || a === b">Comparer</button>
            </form>
            @if (current(); as r) {
              <app-run-card [run]="r" (cancel)="cancel($event)">
                @if (r.result['classes']) {
                  <p class="muted">{{ r.result['method'] }} · recouvrement {{ r.result['overlap_ratio'] * 100 | number: '1.0-0' }} %
                    · {{ r.result['resampled_b_to_a'] ? 'B ré-échantillonné sur la grille de A' : 'grilles identiques' }}</p>
                  <app-class-table [classes]="r.result['classes']" />
                  <div class="row mt">
                    <button class="btn sm" (click)="view('classes')" [class.primary]="shown() === 'classes'">Carte des changements</button>
                    <button class="btn sm" (click)="view('difference')" [class.primary]="shown() === 'difference'">Différence</button>
                    <button class="btn sm" (click)="view('before')" [class.primary]="shown() === 'before'">Avant (A)</button>
                    <button class="btn sm" (click)="view('after')" [class.primary]="shown() === 'after'">Après (B)</button>
                  </div>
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
export class ChangeComponent implements OnDestroy {
  private api = inject(ApiService);
  ctx = inject(ProjectContextService);
  private toast = inject(ToastService);

  rasters = computed(() => this.ctx.layers().filter((l) => l.layer_type === 'raster' && l.role !== 'result'));
  current = signal<AnalysisRun | null>(null);
  shown = signal<'classes' | 'difference' | 'before' | 'after'>('classes');
  mapIds = computed(() => {
    const r = this.current();
    if (r?.status !== 'succeeded') return new Set<string>();
    const out = r.result['output_layers'] ?? {};
    const pick = { classes: out.classes, difference: out.difference, before: r.input_layer_ids[0], after: r.input_layer_ids[1] }[this.shown()];
    return new Set<string>(pick ? [pick] : []);
  });
  mode: 'ndvi' | 'band' = 'ndvi';
  a = '';
  b = '';
  threshold = 0.1;
  band = 1;
  private sub?: Subscription;

  constructor() {
    effect(() => {
      const sorted = [...this.rasters()].filter((l) => l.role === 'satellite').sort((x, y) => this.date(x).localeCompare(this.date(y)));
      if (sorted.length >= 2 && !this.a) {
        this.a = sorted[0].id;
        this.b = sorted[sorted.length - 1].id;
      }
    });
  }

  ngOnDestroy(): void {
    this.sub?.unsubscribe();
  }

  date(l: Layer): string {
    return String(l.source_metadata['datetime'] ?? l.source_metadata['date'] ?? l.created_at).slice(0, 10);
  }

  label(l: Layer): string {
    return `${l.name} (${this.date(l)})`;
  }

  view(v: 'classes' | 'difference' | 'before' | 'after'): void {
    this.shown.set(v);
  }

  run(): void {
    const pid = this.ctx.activeId();
    if (!pid) return;
    this.api.startAnalysis(pid, 'change-detection', {
      layer_a_id: this.a, layer_b_id: this.b, mode: this.mode, threshold: this.threshold, band: this.band,
    }).subscribe({
      next: (r) => {
        this.current.set(r);
        this.shown.set('classes');
        this.sub?.unsubscribe();
        this.sub = this.ctx.track(r.id).subscribe((x) => this.current.set(x));
      },
      error: (e) => this.toast.error(errorMessage(e)),
    });
  }

  cancel(id: string): void {
    this.api.cancelRun(id).subscribe((r) => this.current.set(r));
  }
}
