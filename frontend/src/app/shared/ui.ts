import { DecimalPipe, PercentPipe } from '@angular/common';
import { Component, computed, input, output } from '@angular/core';
import { AnalysisRun, LegendItem, STATUS_LABELS } from '../core/models';

/** États d'interface : chargement, vide, erreur. */
@Component({
  selector: 'app-state',
  template: `
    <div class="state" [class]="kind()">
      @switch (kind()) {
        @case ('loading') { <span class="spinner" aria-hidden="true"></span> }
        @case ('error') { <span class="icon">⚠</span> }
        @default { <span class="icon">◌</span> }
      }
      <div>
        <strong>{{ title() }}</strong>
        @if (text()) { <p>{{ text() }}</p> }
        <ng-content />
      </div>
    </div>
  `,
  styles: `
    .state { display: flex; gap: 14px; align-items: flex-start; padding: 18px; border-radius: 12px;
      background: var(--surface-2); color: var(--text-2); }
    .state.error { background: var(--red-50); color: var(--red-700); }
    .icon { font-size: 22px; line-height: 1; }
    strong { color: var(--text-1); display: block; margin-bottom: 2px; }
    .error strong { color: var(--red-700); }
    p { margin: 2px 0 8px; font-size: 14px; }
  `,
})
export class StateComponent {
  kind = input<'loading' | 'empty' | 'error'>('empty');
  title = input('');
  text = input('');
}

/** Carte de suivi d'un traitement : statut, progression, étapes, annulation, résultat. */
@Component({
  selector: 'app-run-card',
  imports: [PercentPipe],
  template: `
    @let r = run();
    <div class="run" [class]="r.status">
      <div class="head">
        <span class="badge" [class]="r.status">{{ statusLabel() }}</span>
        <strong>{{ r.title }}</strong>
        <span class="ver">v{{ r.algorithm_version }}</span>
        @if (r.status === 'queued' || r.status === 'running') {
          <button class="btn ghost sm" (click)="cancel.emit(r.id)">Annuler</button>
        }
      </div>
      @if (r.status === 'queued' || r.status === 'running') {
        <div class="bar"><div [style.width.%]="r.progress * 100"></div></div>
        <p class="muted">{{ r.steps.at(-1)?.label }} — {{ r.progress | percent }}</p>
      }
      @if (r.status === 'failed') { <p class="err">{{ r.error_message }}</p> }
      @if (r.status === 'cancelled') { <p class="muted">Traitement annulé.</p> }
      @if (r.status === 'succeeded') {
        <ul class="facts">
          @for (f of r.facts; track $index) { <li>{{ f }}</li> }
        </ul>
        @if (r.warnings.length) {
          <div class="warn">
            <strong>Avertissements (résultat partiel possible)</strong>
            <ul>@for (w of r.warnings; track $index) { <li>{{ w }}</li> }</ul>
          </div>
        }
        <ng-content />
      }
    </div>
  `,
  styles: `
    .run { border: 1px solid var(--border); border-radius: 12px; padding: 14px 16px; background: var(--surface); }
    .head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
    .ver { color: var(--text-3); font-size: 12px; margin-right: auto; }
    .bar { height: 6px; background: var(--surface-2); border-radius: 4px; margin-top: 12px; overflow: hidden; }
    .bar div { height: 100%; background: var(--blue-600); transition: width .4s; }
    .facts { margin: 10px 0 0; padding-left: 18px; font-size: 14px; line-height: 1.55; }
    .err { color: var(--red-700); margin: 10px 0 0; }
    .warn { margin-top: 10px; background: var(--amber-50); border-radius: 8px; padding: 8px 12px; font-size: 13px; }
    .warn ul { margin: 4px 0 0; padding-left: 18px; }
  `,
})
export class RunCardComponent {
  run = input.required<AnalysisRun>();
  cancel = output<string>();
  statusLabel = computed(() => STATUS_LABELS[this.run().status]);
}

@Component({
  selector: 'app-legend',
  template: `
    @if (items().length) {
      <div class="legend">
        @if (title()) { <div class="t">{{ title() }}</div> }
        @for (i of items(); track $index) {
          <div class="row"><span class="sw" [style.background]="i.color"></span>{{ i.label }}</div>
        }
      </div>
    }
  `,
  styles: `
    .legend { font-size: 12px; } .t { font-weight: 600; margin-bottom: 4px; }
    .row { display: flex; align-items: center; gap: 6px; margin: 2px 0; }
    .sw { width: 14px; height: 10px; border-radius: 2px; border: 1px solid rgb(0 0 0 / .15); }
  `,
})
export class LegendComponent {
  items = input<LegendItem[]>([]);
  title = input('');
}

@Component({
  selector: 'app-class-table',
  imports: [DecimalPipe, PercentPipe],
  template: `
    <table class="table">
      <thead><tr><th>Classe</th><th>Surface (km²)</th><th>Part</th></tr></thead>
      <tbody>
        @for (c of classes(); track c.label) {
          <tr><td>{{ c.label }}</td><td>{{ c.area_km2 | number: '1.3-3' }}</td><td>{{ c.share | percent: '1.0-1' }}</td></tr>
        }
      </tbody>
    </table>
  `,
})
export class ClassTableComponent {
  classes = input<{ label: string; area_km2: number; share: number }[]>([]);
}
