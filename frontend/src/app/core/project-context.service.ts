import { Injectable, computed, inject, signal } from '@angular/core';
import { Observable, filter, interval, map, startWith, switchMap, takeWhile, tap } from 'rxjs';
import { ApiService } from './api.service';
import { AnalysisRun, Layer, Project } from './models';
import { errorMessage } from './http';

const ACTIVE_KEY = 'geoagent.activeProject';

/** Projet actif partagé entre les pages (carte, assistant, analyses). */
@Injectable({ providedIn: 'root' })
export class ProjectContextService {
  private api = inject(ApiService);

  readonly projects = signal<Project[]>([]);
  readonly active = signal<Project | null>(null);
  readonly layers = signal<Layer[]>([]);
  readonly loading = signal(false);
  readonly error = signal<string | null>(null);
  /** Couches à afficher sur la carte (ids). */
  readonly visible = signal<Set<string>>(new Set());

  readonly activeId = computed(() => this.active()?.id ?? null);
  readonly hasZone = computed(() => !!this.active()?.study_area);

  loadProjects(): void {
    this.loading.set(true);
    this.api.projects().subscribe({
      next: (page) => {
        this.projects.set(page.items);
        this.loading.set(false);
        const wanted = localStorage.getItem(ACTIVE_KEY);
        const current = this.active();
        const pick = page.items.find((p) => p.id === (current?.id ?? wanted)) ?? page.items[0] ?? null;
        if (pick && pick.id !== current?.id) this.select(pick);
        else if (pick) this.active.set(pick);
        else {
          this.active.set(null);
          this.layers.set([]);
        }
      },
      error: (e) => {
        this.error.set(errorMessage(e));
        this.loading.set(false);
      },
    });
  }

  select(project: Project): void {
    this.active.set(project);
    localStorage.setItem(ACTIVE_KEY, project.id);
    this.visible.set(new Set());
    this.refreshLayers();
  }

  selectById(id: string): void {
    const p = this.projects().find((x) => x.id === id);
    if (p) this.select(p);
  }

  refreshLayers(showNew: string[] = []): void {
    const id = this.activeId();
    if (!id) return;
    this.api.layers(id).subscribe({
      next: (layers) => {
        const first = this.layers().length === 0 && this.visible().size === 0;
        this.layers.set(layers);
        const vis = new Set(this.visible());
        if (first) {
          layers.filter((l) => l.layer_type === 'vector' && l.role !== 'result').forEach((l) => vis.add(l.id));
        }
        showNew.forEach((x) => vis.add(x));
        this.visible.set(vis);
      },
      error: (e) => this.error.set(errorMessage(e)),
    });
  }

  refreshProject(): void {
    const id = this.activeId();
    if (!id) return;
    this.api.project(id).subscribe((p) => {
      this.active.set(p);
      this.projects.update((all) => all.map((x) => (x.id === p.id ? p : x)));
    });
  }

  toggle(layerId: string, on?: boolean): void {
    const vis = new Set(this.visible());
    const shouldShow = on ?? !vis.has(layerId);
    if (shouldShow) vis.add(layerId);
    else vis.delete(layerId);
    this.visible.set(vis);
  }

  show(ids: string[]): void {
    const vis = new Set(this.visible());
    ids.forEach((i) => vis.add(i));
    this.visible.set(vis);
  }

  layersByRole(role: string, type?: 'vector' | 'raster'): Layer[] {
    return this.layers().filter((l) => l.role === role && (!type || l.layer_type === type));
  }

  /** Suit un traitement jusqu'à son état final (sondage toutes les 800 ms). */
  track(runId: string): Observable<AnalysisRun> {
    return interval(800).pipe(
      startWith(0),
      switchMap(() => this.api.run(runId)),
      takeWhile((r) => r.status === 'queued' || r.status === 'running', true),
      tap((r) => {
        if (r.status === 'succeeded') this.refreshLayers(r.output_layer_ids.slice(0, 1));
      }),
      filter(Boolean),
      map((r) => r),
    );
  }
}
