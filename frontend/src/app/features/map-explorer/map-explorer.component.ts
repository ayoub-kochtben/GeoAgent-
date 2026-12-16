import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, OnDestroy, computed, inject, signal, viewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/http';
import { AnalysisRun, Geometry, Layer, ROLE_LABELS } from '../../core/models';
import { ProjectContextService } from '../../core/project-context.service';
import { GeoMapComponent } from '../../shared/geo-map.component';
import { ToastService } from '../../shared/toast';
import { RunCardComponent, StateComponent } from '../../shared/ui';
import { ChatComponent } from '../assistant/chat.component';
import { UploadDialogComponent } from '../projects/upload-dialog.component';

const VECTOR_OPS: { value: string; label: string; needs: ('layer' | 'other' | 'distance')[] }[] = [
  { value: 'area', label: 'Surface et périmètre de la zone', needs: [] },
  { value: 'count', label: 'Comptage et densité dans la zone', needs: ['layer'] },
  { value: 'within_distance', label: 'Entités à moins de N m d’une autre couche', needs: ['layer', 'other', 'distance'] },
  { value: 'buffer', label: 'Zone tampon (buffer)', needs: ['layer', 'distance'] },
  { value: 'distance', label: 'Distance minimale entre deux couches', needs: ['layer', 'other'] },
  { value: 'intersection', label: 'Intersection', needs: ['layer', 'other'] },
  { value: 'union', label: 'Union', needs: ['layer', 'other'] },
  { value: 'difference', label: 'Différence', needs: ['layer', 'other'] },
  { value: 'clip', label: 'Découpage selon la zone', needs: ['layer'] },
  { value: 'validate', label: 'Vérifier / réparer les géométries', needs: ['layer'] },
];

@Component({
  selector: 'app-map-explorer',
  imports: [GeoMapComponent, FormsModule, DecimalPipe, DatePipe, RouterLink, RunCardComponent, StateComponent,
    ChatComponent, UploadDialogComponent],
  templateUrl: './map-explorer.component.html',
  styleUrl: './map-explorer.component.scss',
})
export class MapExplorerComponent implements OnDestroy {
  private api = inject(ApiService);
  ctx = inject(ProjectContextService);
  private toast = inject(ToastService);
  map = viewChild(GeoMapComponent);

  tab = signal<'layers' | 'analysis'>('layers');
  chatOpen = signal(true);
  uploadOpen = signal(false);
  search = '';
  searchResults = signal<{ label: string; lat: number; lon: number; bbox: number[] | null }[]>([]);
  searchMsg = signal<string | null>(null);
  roleLabels = ROLE_LABELS;
  ops = VECTOR_OPS;

  order = signal<string[]>([]);
  orderedLayers = computed(() => {
    const layers = this.ctx.layers();
    const order = this.order();
    const known = order.filter((id) => layers.some((l) => l.id === id));
    const rest = layers.filter((l) => !known.includes(l.id)).map((l) => l.id).reverse();
    const ids = [...rest, ...known];
    return ids.map((id) => layers.find((l) => l.id === id)!).filter(Boolean);
  });
  vectorLayers = computed(() => this.ctx.layers().filter((l) => l.layer_type === 'vector'));

  op = 'area';
  layerId = '';
  otherId = '';
  distance = 500;
  repair = false;
  currentRun = signal<AnalysisRun | null>(null);
  runs = signal<AnalysisRun[]>([]);
  private sub?: Subscription;

  needs(n: 'layer' | 'other' | 'distance'): boolean {
    return VECTOR_OPS.find((o) => o.value === this.op)?.needs.includes(n) ?? false;
  }

  ngOnDestroy(): void {
    this.sub?.unsubscribe();
  }

  // ------------------------------------------------------------ zone
  onZoneChange(geom: Geometry | null): void {
    const pid = this.ctx.activeId();
    if (!pid) {
      this.toast.error('Créez ou sélectionnez un projet avant de dessiner une zone.');
      return;
    }
    const body = geom ? { study_area: geom } : { clear_study_area: true };
    this.api.updateProject(pid, body).subscribe({
      next: (p) => {
        this.ctx.active.set(p);
        this.ctx.projects.update((all) => all.map((x) => (x.id === p.id ? p : x)));
        this.toast.success(geom ? `Zone d'étude enregistrée (${p.study_area_km2?.toFixed(2)} km²).` : 'Zone supprimée.');
      },
      error: (e) => this.toast.error(errorMessage(e)),
    });
  }

  importZone(ev: Event): void {
    const file = (ev.target as HTMLInputElement).files?.[0];
    if (!file) return;
    file.text().then((txt) => {
      try {
        this.onZoneChange(JSON.parse(txt));
      } catch {
        this.toast.error('Fichier GeoJSON illisible.');
      }
    });
  }

  exportZone(): void {
    const pid = this.ctx.activeId();
    if (pid) this.api.download(`/api/v1/projects/${pid}/study-area.geojson`, `zone-${pid.slice(0, 8)}.geojson`);
  }

  // ------------------------------------------------------------ recherche
  doSearch(): void {
    const q = this.search.trim();
    if (q.length < 2) return;
    this.searchMsg.set(null);
    this.api.geocode(q).subscribe({
      next: (r) => {
        this.searchResults.set(r.results);
        if (r.results.length === 1) this.goTo(r.results[0]);
        if (!r.results.length) this.searchMsg.set(r.message ?? 'Aucun résultat.');
      },
      error: (e) => this.searchMsg.set(errorMessage(e)),
    });
  }

  goTo(r: { lat: number; lon: number; bbox: number[] | null }): void {
    this.map()?.flyTo(r.lat, r.lon, r.bbox);
    this.searchResults.set([]);
  }

  // ------------------------------------------------------------ couches
  move(layer: Layer, dir: -1 | 1): void {
    const ids = this.orderedLayers().map((l) => l.id);
    const i = ids.indexOf(layer.id);
    const j = i + dir;
    if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    this.order.set(ids);
  }

  zoomTo(layer: Layer): void {
    this.ctx.toggle(layer.id, true);
    this.map()?.fitLayer(layer);
  }

  download(layer: Layer, fmt: 'native' | 'gpkg'): void {
    const ext = layer.layer_type === 'raster' ? 'tif' : fmt === 'gpkg' ? 'gpkg' : 'geojson';
    const url = fmt === 'gpkg' ? `/api/v1/layers/${layer.id}/download.gpkg` : `/api/v1/layers/${layer.id}/download`;
    this.api.download(url, `${layer.name.replace(/[^\w\-]+/g, '_').slice(0, 60)}.${ext}`);
  }

  remove(layer: Layer): void {
    if (!confirm(`Supprimer définitivement la couche « ${layer.name} » et son fichier ?`)) return;
    this.api.deleteLayer(layer.id).subscribe({
      next: () => {
        this.toast.success('Couche supprimée.');
        this.ctx.toggle(layer.id, false);
        this.ctx.refreshLayers();
      },
      error: (e) => this.toast.error(errorMessage(e)),
    });
  }

  onUploaded(layer: Layer): void {
    this.uploadOpen.set(false);
    this.toast.success(`Couche « ${layer.name} » importée.`);
    this.ctx.refreshLayers([layer.id]);
    setTimeout(() => this.map()?.fitLayer(layer), 300);
  }

  showLayers(ids: string[]): void {
    this.ctx.refreshLayers(ids);
  }

  // ------------------------------------------------------------ analyses
  openAnalysis(): void {
    this.tab.set('analysis');
    this.loadRuns();
  }

  loadRuns(): void {
    const pid = this.ctx.activeId();
    if (pid) this.api.runs(pid, { size: 15 }).subscribe((p) => this.runs.set(p.items));
  }

  runVector(): void {
    const pid = this.ctx.activeId();
    if (!pid) return;
    const params: Record<string, unknown> = { operation: this.op };
    if (this.needs('layer')) params['layer_id'] = this.layerId || null;
    if (this.needs('other')) params['other_layer_id'] = this.otherId || null;
    if (this.needs('distance')) params['distance_m'] = this.distance;
    if (this.op === 'validate') params['repair'] = this.repair;
    this.api.startAnalysis(pid, 'vector', params).subscribe({
      next: (run) => this.follow(run),
      error: (e) => this.toast.error(errorMessage(e)),
    });
  }

  follow(run: AnalysisRun): void {
    this.currentRun.set(run);
    this.sub?.unsubscribe();
    this.sub = this.ctx.track(run.id).subscribe((r) => {
      this.currentRun.set(r);
      if (r.status === 'succeeded') {
        this.ctx.show(r.output_layer_ids);
        this.loadRuns();
      }
    });
  }

  cancel(id: string): void {
    this.api.cancelRun(id).subscribe((r) => this.currentRun.set(r));
  }

  toggleChat(): void {
    this.chatOpen.set(!this.chatOpen());
    this.map()?.invalidate();
  }
}
