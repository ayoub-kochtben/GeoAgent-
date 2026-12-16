import { DatePipe } from '@angular/common';
import { Component, effect, inject, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/http';
import { AnalysisRun, Report } from '../../core/models';
import { ProjectContextService } from '../../core/project-context.service';
import { ToastService } from '../../shared/toast';
import { StateComponent } from '../../shared/ui';

@Component({
  selector: 'app-reports',
  imports: [FormsModule, DatePipe, StateComponent],
  template: `
    <div class="page">
      <div class="page-head">
        <div><h1>Rapports</h1><p>Rapports PDF : zone, sources et dates, méthode et paramètres, carte et légende, indicateurs, limites.</p></div>
      </div>
      @if (ctx.active()) {
        <form class="card gen" (ngSubmit)="generate()">
          <h2>Générer un rapport — {{ ctx.active()!.name }}</h2>
          <div class="row fields">
            <label class="grow">Analyse documentée
              <select [(ngModel)]="runId" name="run">
                <option value="">— synthèse du projet (sans analyse) —</option>
                @for (r of runs(); track r.id) { <option [value]="r.id">{{ r.title }} · {{ r.created_at | date: 'dd/MM HH:mm' }}</option> }
              </select>
            </label>
            <label class="grow">Question de départ <input [(ngModel)]="question" name="q" maxlength="2000" /></label>
            <button class="btn primary" [disabled]="busy()">{{ busy() ? 'Génération…' : 'Générer le PDF' }}</button>
          </div>
        </form>
      }
      @if (error()) { <app-state kind="error" title="Erreur" [text]="error()!" /> }
      @else if (!reports().length) { <app-state title="Aucun rapport" text="Générez un rapport depuis une analyse terminée ou via l'assistant." /> }
      @else {
        <div class="card">
          <table class="table">
            <thead><tr><th>Titre</th><th>Question</th><th>Statut</th><th>Date</th><th></th></tr></thead>
            <tbody>
              @for (r of reports(); track r.id) {
                <tr>
                  <td><strong>{{ r.title }}</strong></td>
                  <td class="muted">{{ r.question || '—' }}</td>
                  <td><span class="badge" [class]="r.status">{{ r.status }}</span>
                    @if (r.error_message) { <div class="field-err">{{ r.error_message }}</div> }</td>
                  <td class="muted">{{ r.created_at | date: 'dd/MM/yyyy HH:mm' }}</td>
                  <td>@if (r.status === 'succeeded') { <button class="btn sm primary" (click)="download(r)">Télécharger</button> }</td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      }
    </div>
  `,
  styles: `.gen { margin-bottom: 16px; } .fields { align-items: flex-end; } .grow { flex: 1; min-width: 220px; }`,
})
export class ReportsComponent {
  private api = inject(ApiService);
  private toast = inject(ToastService);
  ctx = inject(ProjectContextService);
  reports = signal<Report[]>([]);
  runs = signal<AnalysisRun[]>([]);
  error = signal<string | null>(null);
  busy = signal(false);
  runId = '';
  question = '';

  constructor() {
    effect(() => {
      const pid = this.ctx.activeId();
      this.load();
      if (pid) {
        this.api.runs(pid, { size: 50 }).subscribe((p) => {
          this.runs.set(p.items.filter((r) => r.status === 'succeeded'));
          this.runId = this.runs()[0]?.id ?? '';
        });
      }
    });
  }

  load(): void {
    this.api.reports().subscribe({ next: (p) => this.reports.set(p.items), error: (e) => this.error.set(errorMessage(e)) });
  }

  generate(): void {
    const pid = this.ctx.activeId();
    if (!pid) return;
    this.busy.set(true);
    this.api.createReport(pid, { analysis_run_id: this.runId || null, question: this.question }).subscribe({
      next: (r) => {
        this.busy.set(false);
        this.toast.success('Rapport généré.');
        this.load();
        this.download(r);
      },
      error: (e) => {
        this.busy.set(false);
        this.toast.error(errorMessage(e));
      },
    });
  }

  download(r: Report): void {
    this.api.download(`/api/v1/reports/${r.id}/download`, `geoagent-rapport-${r.id.slice(0, 8)}.pdf`);
  }
}
