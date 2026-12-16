import { DecimalPipe } from '@angular/common';
import { Component, inject, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/http';
import { Layer, LayerRole, ROLE_LABELS, UploadPreview } from '../../core/models';

/** Import en deux temps : aperçu validé par le serveur (rien n'est enregistré), puis confirmation. */
@Component({
  selector: 'app-upload-dialog',
  imports: [FormsModule, DecimalPipe],
  template: `
    <div class="backdrop" (click)="close.emit()"></div>
    <div class="dialog card" role="dialog" aria-modal="true" aria-labelledby="upl-title">
      <h2 id="upl-title">Importer une couche</h2>
      <p class="muted">GeoJSON, GeoPackage, Shapefile (ZIP avec .shp/.shx/.dbf/.prj) ou GeoTIFF. Le fichier est validé
        côté serveur ; il n'est jamais exécuté.</p>
      <label>Fichier
        <input type="file" accept=".geojson,.json,.gpkg,.zip,.tif,.tiff" (change)="pick($event)" />
      </label>
      <div class="row two">
        <label>CRS (si absent du fichier)
          <input [(ngModel)]="crs" placeholder="ex. EPSG:4326 ou EPSG:32632" />
        </label>
        <label class="check"><input type="checkbox" [(ngModel)]="repair" /> Réparer les géométries invalides</label>
      </div>
      @if (file() && !preview()) {
        <button class="btn" (click)="inspect()" [disabled]="busy()">{{ busy() ? 'Analyse…' : 'Afficher l’aperçu' }}</button>
      }
      @if (error()) { <div class="alert error">{{ error() }}</div> }
      @if (preview(); as p) {
        <div class="preview">
          <table class="table">
            <tbody>
              <tr><th>Type</th><td>{{ p.layer_type === 'vector' ? 'Vecteur' : 'Raster' }}
                @if (p.geometry_types.length) { ({{ p.geometry_types.join(', ') }}) }</td></tr>
              @if (p.feature_count !== null) { <tr><th>Entités</th><td>{{ p.feature_count }}</td></tr> }
              <tr><th>CRS source</th><td>{{ p.metadata['source_crs'] ?? p.metadata['native_crs'] ?? p.crs }}</td></tr>
              <tr><th>Emprise (WGS84)</th><td>{{ p.bounds[0] | number: '1.4-4' }}, {{ p.bounds[1] | number: '1.4-4' }} →
                {{ p.bounds[2] | number: '1.4-4' }}, {{ p.bounds[3] | number: '1.4-4' }}</td></tr>
              @if (p.metadata['resolution']) {
                <tr><th>Résolution</th><td>{{ p.metadata['resolution'][0] | number: '1.0-6' }} {{ p.metadata['resolution_unit'] }} ·
                  {{ p.metadata['band_count'] }} bande(s)</td></tr>
              }
            </tbody>
          </table>
          @for (w of p.warnings; track $index) { <div class="alert warn">{{ w }}</div> }
          <div class="row two">
            <label>Nom <input [(ngModel)]="name" /></label>
            <label>Thème (rôle)
              <select [(ngModel)]="role">
                @for (r of roles; track r) { <option [value]="r">{{ roleLabels[r] }}</option> }
              </select>
            </label>
          </div>
        </div>
      }
      <div class="row end">
        <button class="btn ghost" (click)="close.emit()">Annuler</button>
        <button class="btn primary" [disabled]="!preview() || busy()" (click)="confirm()">
          {{ busy() && preview() ? 'Import…' : 'Valider l’import' }}
        </button>
      </div>
    </div>
  `,
  styles: `
    .backdrop { position: fixed; inset: 0; background: rgb(10 37 64 / .35); z-index: 3000; }
    .dialog { position: fixed; z-index: 3001; top: 50%; left: 50%; transform: translate(-50%, -50%); width: min(620px, 94vw);
      max-height: 90vh; overflow: auto; display: flex; flex-direction: column; gap: 12px; }
    .two { align-items: flex-end; } .two label { flex: 1; }
    .end { justify-content: flex-end; }
    .preview { display: flex; flex-direction: column; gap: 10px; }
    .table th { width: 140px; text-transform: none; font-size: 13px; }
  `,
})
export class UploadDialogComponent {
  private api = inject(ApiService);
  projectId = input.required<string>();
  close = output<void>();
  uploaded = output<Layer>();

  file = signal<File | null>(null);
  preview = signal<UploadPreview | null>(null);
  busy = signal(false);
  error = signal<string | null>(null);
  crs = '';
  repair = false;
  name = '';
  role: LayerRole = 'other';
  roles = Object.keys(ROLE_LABELS).filter((r) => r !== 'result') as LayerRole[];
  roleLabels = ROLE_LABELS;

  pick(ev: Event): void {
    const f = (ev.target as HTMLInputElement).files?.[0] ?? null;
    this.file.set(f);
    this.preview.set(null);
    this.error.set(null);
    if (f) this.inspect();
  }

  inspect(): void {
    const f = this.file();
    if (!f) return;
    this.busy.set(true);
    this.error.set(null);
    this.api.previewUpload(this.projectId(), f, this.crs || undefined, this.repair).subscribe({
      next: (p) => {
        this.preview.set(p);
        this.name = p.name;
        this.role = p.suggested_role;
        this.busy.set(false);
      },
      error: (e) => {
        this.error.set(errorMessage(e));
        this.busy.set(false);
      },
    });
  }

  confirm(): void {
    const f = this.file();
    if (!f) return;
    this.busy.set(true);
    this.api.upload(this.projectId(), f, { crs: this.crs || undefined, repair: this.repair, role: this.role, name: this.name })
      .subscribe({
        next: (layer) => this.uploaded.emit(layer),
        error: (e) => {
          this.error.set(errorMessage(e));
          this.busy.set(false);
        },
      });
  }
}
