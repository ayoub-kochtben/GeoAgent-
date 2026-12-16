import {
  AfterViewInit, Component, ElementRef, OnDestroy, effect, inject, input, output, signal, viewChild,
} from '@angular/core';
import type { Feature, Geometry as GeoJsonGeometry } from 'geojson';
import * as L from 'leaflet';
import { ApiService } from '../core/api.service';
import { Geometry, Layer, LegendItem } from '../core/models';
import { LegendComponent } from './ui';

const ROLE_STYLE: Record<string, L.PathOptions> = {
  buildings: { color: '#8d4a2b', weight: 1, fillColor: '#d9825b', fillOpacity: 0.6 },
  roads: { color: '#455a64', weight: 2.5 },
  water: { color: '#1e88e5', weight: 3 },
  boundary: { color: '#6a1b9a', weight: 2, fill: false, dashArray: '4 4' },
  result: { color: '#e65100', weight: 2, fillColor: '#ffb74d', fillOpacity: 0.35 },
  other: { color: '#00897b', weight: 2, fillOpacity: 0.3 },
};
const ZONE_STYLE: L.PathOptions = { color: '#0b3d62', weight: 2.5, fillColor: '#1565c0', fillOpacity: 0.06 };

interface Rendered {
  layer: L.Layer;
  legend?: LegendItem[];
  name: string;
  url?: string;
}

/** Carte Leaflet réutilisable : fonds OSM, zone d'étude (dessin optionnel), couches vecteur/raster et légendes. */
@Component({
  selector: 'app-geo-map',
  imports: [LegendComponent],
  template: `
    <div class="wrap">
      <div #host class="map" role="application" aria-label="Carte interactive"></div>
      <div class="coords" aria-live="off">{{ cursor() }}</div>
      @if (loadingCount() > 0) { <div class="loading"><span class="spinner"></span> Chargement des couches…</div> }
      @if (legends().length) {
        <div class="legends">
          @for (l of legends(); track l.name) { <app-legend [items]="l.items" [title]="l.name" /> }
        </div>
      }
    </div>
  `,
  styles: `
    :host { display: block; position: relative; height: 100%; min-height: 320px; }
    .wrap, .map { position: absolute; inset: 0; }
    .map { border-radius: inherit; }
    .coords { position: absolute; left: 10px; bottom: 26px; z-index: 800; background: rgb(255 255 255 / .9);
      padding: 2px 8px; border-radius: 6px; font: 12px ui-monospace, monospace; color: #263238; }
    .legends { position: absolute; right: 10px; bottom: 26px; z-index: 800; background: rgb(255 255 255 / .94);
      padding: 8px 10px; border-radius: 8px; max-height: 45%; overflow: auto; box-shadow: 0 2px 8px rgb(0 0 0 / .15);
      display: flex; flex-direction: column; gap: 8px; max-width: 260px; }
    .loading { position: absolute; top: 10px; left: 50%; transform: translateX(-50%); z-index: 800; background: #fff;
      padding: 4px 12px; border-radius: 20px; font-size: 13px; box-shadow: 0 2px 8px rgb(0 0 0 / .15);
      display: flex; gap: 8px; align-items: center; }
  `,
})
export class GeoMapComponent implements AfterViewInit, OnDestroy {
  private api = inject(ApiService);
  private host = viewChild.required<ElementRef<HTMLDivElement>>('host');

  zone = input<Geometry | null>(null);
  layers = input<Layer[]>([]);
  visibleIds = input<Set<string>>(new Set());
  order = input<string[]>([]);
  editable = input(false);
  fitZone = input(true);

  zoneChange = output<Geometry | null>();

  readonly cursor = signal('');
  readonly legends = signal<{ name: string; items: LegendItem[] }[]>([]);
  readonly loadingCount = signal(0);

  private map?: L.Map;
  private zoneLayer?: L.GeoJSON;
  private rendered = new Map<string, Rendered>();
  private searchMarker?: L.Layer;
  private ready = signal(false);
  private fittedZone = false;

  constructor() {
    effect(() => {
      const z = this.zone();
      if (this.ready()) this.renderZone(z);
    });
    effect(() => {
      const layers = this.layers();
      const visible = this.visibleIds();
      if (this.ready()) this.syncLayers(layers, visible);
    });
    effect(() => {
      const order = this.order();
      if (this.ready()) this.applyOrder(order);
    });
  }

  async ngAfterViewInit(): Promise<void> {
    if (this.editable()) {
      // Geoman s'enregistre via un hook d'initialisation de L.Map : il doit être chargé avant la création de la carte.
      (window as unknown as { L: typeof L }).L = L;
      await import('@geoman-io/leaflet-geoman-free');
    }
    const map = L.map(this.host().nativeElement, { zoomControl: true, preferCanvas: false }).setView([34.2, 9.6], 6);
    const osm = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    }).addTo(map);
    const light = L.tileLayer('https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png', {
      maxZoom: 19, subdomains: 'abcd',
      attribution: '&copy; OpenStreetMap contributors &copy; <a href="https://carto.com/attributions">CARTO</a>',
    });
    L.control.layers({ 'OpenStreetMap': osm, 'Clair (CARTO)': light }, {}, { position: 'topright' }).addTo(map);
    L.control.scale({ imperial: false }).addTo(map);
    map.on('mousemove', (e: L.LeafletMouseEvent) =>
      this.cursor.set(`${e.latlng.lat.toFixed(5)}, ${e.latlng.lng.toFixed(5)}`));
    map.on('mouseout', () => this.cursor.set(''));
    this.map = map;
    if (this.editable()) await this.enableDrawing(map);
    this.ready.set(true);
    setTimeout(() => {
      map.invalidateSize();
      if (this.fitZone()) this.fitToZone(); // recadrage une fois la taille finale connue
    }, 80);
  }

  ngOnDestroy(): void {
    this.rendered.forEach((r) => r.url && URL.revokeObjectURL(r.url));
    this.map?.remove();
  }

  // -------------------------------------------------------------- API publique
  flyTo(lat: number, lon: number, bbox?: number[] | null): void {
    if (!this.map) return;
    this.searchMarker?.remove();
    this.searchMarker = L.circleMarker([lat, lon], { radius: 7, color: '#c62828', weight: 2, fillOpacity: 0.4 }).addTo(this.map);
    if (bbox && bbox.length === 4) {
      this.map.fitBounds([[bbox[0], bbox[2]], [bbox[1], bbox[3]]], { maxZoom: 15 });
    } else {
      this.map.setView([lat, lon], 14);
    }
  }

  fitLayer(layer: Layer): void {
    if (this.map && layer.bounds) {
      const [w, s, e, n] = layer.bounds;
      this.map.fitBounds([[s, w], [n, e]], { padding: [20, 20] });
    }
  }

  fitToZone(): void {
    if (this.map && this.zoneLayer && this.zoneLayer.getLayers().length) {
      this.map.fitBounds(this.zoneLayer.getBounds(), { padding: [30, 30] });
    }
  }

  invalidate(): void {
    setTimeout(() => this.map?.invalidateSize(), 60);
  }

  // -------------------------------------------------------------- zone d'étude
  private async enableDrawing(map: L.Map): Promise<void> {
    const pm = (map as any).pm;
    if (!pm) {
      console.warn('Outils de dessin indisponibles (Geoman non chargé).');
      return;
    }
    pm.setLang('fr');
    pm.addControls({
      position: 'topleft', drawMarker: false, drawCircleMarker: false, drawPolyline: false, drawCircle: false,
      drawText: false, cutPolygon: false, rotateMode: false, dragMode: false, drawRectangle: true, drawPolygon: true,
      editMode: true, removalMode: true,
    });
    pm.setGlobalOptions({ pathOptions: ZONE_STYLE, allowSelfIntersection: false });
    map.on('pm:create', (e: any) => {
      const geom = (e.layer as L.Polygon).toGeoJSON().geometry as Geometry;
      e.layer.remove();
      this.zoneChange.emit(geom);
    });
    map.on('pm:remove', (e: any) => {
      if (this.zoneLayer?.hasLayer(e.layer)) this.zoneChange.emit(null);
    });
  }

  private renderZone(z: Geometry | null): void {
    if (!this.map) return;
    this.zoneLayer?.remove();
    this.zoneLayer = undefined;
    if (!z) return;
    this.zoneLayer = L.geoJSON(z as GeoJsonGeometry, { style: () => ZONE_STYLE, pmIgnore: !this.editable() } as any)
      .addTo(this.map);
    this.zoneLayer.eachLayer((l: any) => {
      l.on('pm:edit', () => this.zoneChange.emit(l.toGeoJSON().geometry as Geometry));
    });
    if (this.fitZone() && !this.fittedZone) {
      this.fittedZone = true;
      this.fitToZone();
    }
  }

  // -------------------------------------------------------------- couches
  private syncLayers(layers: Layer[], visible: Set<string>): void {
    if (!this.map) return;
    const byId = new Map(layers.map((l) => [l.id, l]));
    for (const [id, r] of this.rendered) {
      if (!visible.has(id) || !byId.has(id)) {
        r.layer.remove();
        if (r.url) URL.revokeObjectURL(r.url);
        this.rendered.delete(id);
      }
    }
    for (const id of visible) {
      const layer = byId.get(id);
      if (!layer || this.rendered.has(id)) continue;
      this.rendered.set(id, { layer: L.layerGroup(), name: layer.name }); // réservation pendant le chargement
      this.loadingCount.update((n) => n + 1);
      if (layer.layer_type === 'vector') this.addVector(layer);
      else this.addRaster(layer);
    }
    this.updateLegends();
  }

  private done(): void {
    this.loadingCount.update((n) => Math.max(0, n - 1));
    this.applyOrder(this.order());
    this.updateLegends();
  }

  private addVector(layer: Layer): void {
    this.api.layerGeojson(layer.id).subscribe({
      next: (fc) => {
        if (!this.rendered.has(layer.id) || !this.map) return this.done();
        const style = ROLE_STYLE[layer.role] ?? ROLE_STYLE['other'];
        const gj = L.geoJSON(fc, {
          pmIgnore: true,
          style: () => style,
          pointToLayer: (_f: Feature, latlng: L.LatLng) => L.circleMarker(latlng, { radius: 4, ...style, fillOpacity: 0.8 }),
          onEachFeature: (f: Feature, l: L.Layer) => l.bindPopup(() => this.popup(layer.name, f.properties ?? {})),
        } as any).addTo(this.map);
        this.rendered.set(layer.id, {
          layer: gj, name: layer.name, legend: [{ color: (style.fillColor ?? style.color) as string, label: layer.name }],
        });
        this.done();
      },
      error: () => this.done(),
    });
  }

  private addRaster(layer: Layer): void {
    this.api.rasterPreview(layer.id).subscribe({
      next: (p) => {
        if (!this.rendered.has(layer.id) || !this.map) {
          URL.revokeObjectURL(p.url);
          return this.done();
        }
        const overlay = L.imageOverlay(p.url, p.bounds, { opacity: 0.85, interactive: false }).addTo(this.map);
        this.rendered.set(layer.id, { layer: overlay, name: layer.name, legend: p.legend, url: p.url });
        this.done();
      },
      error: () => this.done(),
    });
  }

  /** Popup construit par le DOM (textContent) : les attributs importés ne sont jamais interprétés comme HTML. */
  private popup(title: string, props: Record<string, unknown>): HTMLElement {
    const root = document.createElement('div');
    root.className = 'feature-popup';
    const h = document.createElement('strong');
    h.textContent = title;
    root.appendChild(h);
    const table = document.createElement('table');
    Object.entries(props).slice(0, 20).forEach(([k, v]) => {
      const tr = document.createElement('tr');
      const th = document.createElement('th');
      th.textContent = k;
      const td = document.createElement('td');
      td.textContent = v === null || v === undefined ? '—' : String(v);
      tr.append(th, td);
      table.appendChild(tr);
    });
    root.appendChild(table);
    return root;
  }

  private applyOrder(order: string[]): void {
    order.forEach((id, i) => {
      const r = this.rendered.get(id);
      if (!r) return;
      if (r.layer instanceof L.ImageOverlay) r.layer.setZIndex(10 + order.length - i);
    });
    [...order].reverse().forEach((id) => {
      const r = this.rendered.get(id);
      if (r && r.layer instanceof L.GeoJSON) r.layer.bringToFront();
    });
    this.zoneLayer?.bringToFront();
  }

  private updateLegends(): void {
    const items: { name: string; items: LegendItem[] }[] = [];
    for (const r of this.rendered.values()) {
      if (r.legend?.length) items.push({ name: r.name, items: r.legend });
    }
    this.legends.set(items);
  }
}
