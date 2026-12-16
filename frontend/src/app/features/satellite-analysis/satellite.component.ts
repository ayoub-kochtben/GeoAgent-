import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, OnDestroy, computed, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/http';
import { AnalysisRun, Scene } from '../../core/models';
import { ProjectContextService } from '../../core/project-context.service';
import { GeoMapComponent } from '../../shared/geo-map.component';
import { ToastService } from '../../shared/toast';
import { ClassTableComponent, RunCardComponent, StateComponent } from '../../shared/ui';

function iso(d: Date): string {
  return d.toISOString().slice(0, 10);
}

@Component({
  selector: 'app-satellite',
  imports: [FormsModule, DatePipe, DecimalPipe, RouterLink, GeoMapComponent, RunCardComponent, ClassTableComponent, StateComponent],
  template: `
    <div class="page">
      <div class="page-head">
        <div><h1>Analyse satellitaire</h1>
          <p>Recherche de scènes Sentinel-2 L2A (catalogue STAC ouvert), import des bandes rouge/PIR sur la zone, calcul du NDVI.</p></div>
      </div>
      @if (!ctx.active()) {
        <app-state title="Aucun projet actif"><a class="btn sm primary" routerLink="/projects">Mes projets</a></app-state>
      } @else {
        <div class="layout">
          <div class="col">
            <form class="card form" (ngSubmit)="search()">
              <h2>1. Rechercher des scènes</h2>
              @if (!ctx.hasZone()) { <div class="alert warn">Définissez d'abord une zone d'étude dans Map Explorer.</div> }
              <div class="weights">
                <label>Début <input type="date" [(ngModel)]="start" name="start" /></label>
                <label>Fin <input type="date" [(ngModel)]="end" name="end" /></label>
                <label>Nuages max (%) <input type="number" min="0" max="100" [(ngModel)]="cloud" name="cloud" /></label>
              </div>
              <button class="btn" [disabled]="!ctx.hasZone() || searching()">{{ searching() ? 'Recherche…' : 'Rechercher' }}</button>
              @if (searchMsg()) { <div class="alert warn">{{ searchMsg() }}</div> }
              @if (scenes().length) {
                <table class="table scenes">
                  <thead><tr><th>Date</th><th>Nuages</th><th>Tuile</th><th></th></tr></thead>
                  <tbody>
                    @for (s of scenes(); track s.id) {
                      <tr><td>{{ s.datetime | date: 'yyyy-MM-dd' }}</td><td>{{ s.cloud_cover | number: '1.0-1' }} %</td>
                        <td>{{ s.mgrs_tile }}</td>
                        <td><button type="button" class="btn sm" [disabled]="importing() === s.id || !s.has_red_nir" (click)="importScene(s)">
                          {{ importing() === s.id ? 'Import…' : 'Importer' }}</button></td></tr>
                    }
                  </tbody>
                </table>
                <p class="muted">Résolution 10 m. Seule la fenêtre couvrant la zone est téléchargée. Licence : données Copernicus Sentinel.</p>
              }
            </form>

            <form class="card form" (ngSubmit)="ndvi()">
              <h2>2. Calculer le NDVI</h2>
              <p class="muted">NDVI = (PIR − Rouge) / (PIR + Rouge). NoData et divisions par zéro exclus.</p>
              <label>Image (bandes rouge + PIR)
                <select [(ngModel)]="layerId" name="layer">
                  <option value="">— choisir —</option>
                  @for (l of satLayers(); track l.id) {
                    <option [value]="l.id">{{ l.name }}{{ l.source_metadata['synthetic'] ? ' — synthétique' : '' }}</option>
                  }
                </select>
              </label>
              @if (!satLayers().length) {
                <app-state title="Aucune image satellite" text="Importez une scène ci-dessus ou chargez le projet de démonstration (données d'exemple étiquetées)." />
              }
              <button class="btn primary" [disabled]="!layerId">Calculer</button>
            </form>
            @if (current(); as r) {
              <app-run-card [run]="r" (cancel)="cancel($event)">
                @if (r.result['classes']) { <app-class-table [classes]="r.result['classes']" /> }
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
export class SatelliteComponent implements OnDestroy {
  private api = inject(ApiService);
  ctx = inject(ProjectContextService);
  private toast = inject(ToastService);

  satLayers = computed(() => this.ctx.layers().filter((l) => l.layer_type === 'raster' && l.role === 'satellite'));
  scenes = signal<Scene[]>([]);
  searching = signal(false);
  searchMsg = signal<string | null>(null);
  importing = signal<string | null>(null);
  current = signal<AnalysisRun | null>(null);
  mapIds = computed(() => {
    const r = this.current();
    return new Set<string>(r?.status === 'succeeded' ? r.output_layer_ids : []);
  });
  start = iso(new Date(Date.now() - 90 * 86400000));
  end = iso(new Date());
  cloud = 20;
  layerId = '';
  private sub?: Subscription;

  constructor() {
    effect(() => {
      const first = this.satLayers()[0];
      if (first && !this.layerId) this.layerId = first.id;
    });
  }

  ngOnDestroy(): void {
    this.sub?.unsubscribe();
  }

  search(): void {
    const pid = this.ctx.activeId();
    if (!pid) return;
    this.searching.set(true);
    this.searchMsg.set(null);
    this.api.searchScenes(pid, { start: this.start, end: this.end, max_cloud: this.cloud }).subscribe({
      next: (r) => {
        this.searching.set(false);
        this.scenes.set(r.scenes);
        if (!r.available) this.searchMsg.set(r.message ?? 'Source indisponible.');
        else if (!r.scenes.length) this.searchMsg.set('Aucune scène sur cette période avec ce seuil de nuages.');
      },
      error: (e) => {
        this.searching.set(false);
        this.searchMsg.set(errorMessage(e));
      },
    });
  }

  importScene(s: Scene): void {
    const pid = this.ctx.activeId();
    if (!pid) return;
    this.importing.set(s.id);
    this.api.importScene(pid, s.id).subscribe({
      next: (layer) => {
        this.importing.set(null);
        this.toast.success(`Scène importée : ${layer.name}`);
        this.ctx.refreshLayers();
        this.layerId = layer.id;
      },
      error: (e) => {
        this.importing.set(null);
        this.toast.error(errorMessage(e));
      },
    });
  }

  ndvi(): void {
    const pid = this.ctx.activeId();
    if (!pid) return;
    this.api.startAnalysis(pid, 'ndvi', { layer_id: this.layerId }).subscribe({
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
}
