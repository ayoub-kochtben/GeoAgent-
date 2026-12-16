import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { Router } from '@angular/router';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/http';
import { Project } from '../../core/models';
import { ProjectContextService } from '../../core/project-context.service';
import { ToastService } from '../../shared/toast';
import { StateComponent } from '../../shared/ui';

@Component({
  selector: 'app-projects',
  imports: [ReactiveFormsModule, DatePipe, DecimalPipe, StateComponent],
  template: `
    <div class="page">
      <div class="page-head">
        <div><h1>Mes projets</h1><p>Un projet regroupe une zone d'étude, des couches, des analyses et des rapports.</p></div>
        <div class="actions">
          <button class="btn ghost" (click)="demo()" [disabled]="busy()">Projet de démonstration (Sfax)</button>
        </div>
      </div>

      <form class="card create" [formGroup]="form" (ngSubmit)="create()">
        <h2>Nouveau projet</h2>
        <div class="row fields">
          <label class="grow">Nom
            <input formControlName="name" maxlength="120" placeholder="ex. Sfax — oued Ezzit" />
            @if (form.controls.name.touched && form.controls.name.invalid) { <span class="field-err">Nom requis.</span> }
          </label>
          <label class="grow2">Description <input formControlName="description" maxlength="4000" /></label>
          <button class="btn primary" [disabled]="busy()">Créer</button>
        </div>
        <p class="muted">La zone d'étude se dessine ensuite dans Map Explorer (rectangle ou polygone) ou s'importe en GeoJSON.</p>
      </form>

      @if (ctx.loading() && !ctx.projects().length) {
        <app-state kind="loading" title="Chargement des projets…" />
      } @else if (!ctx.projects().length) {
        <app-state title="Aucun projet" text="Créez un projet ci-dessus ou chargez la démonstration." />
      } @else {
        <div class="card">
          <table class="table">
            <thead><tr><th>Nom</th><th>Zone</th><th>Couches</th><th>Analyses</th><th>Mis à jour</th><th></th></tr></thead>
            <tbody>
              @for (p of ctx.projects(); track p.id) {
                <tr [class.active]="p.id === ctx.activeId()">
                  <td><strong>{{ p.name }}</strong>
                    @if (p.is_demo) { <span class="chip demo">démo synthétique</span> }
                    <div class="muted">{{ p.description }}</div></td>
                  <td>{{ p.study_area_km2 !== null ? (p.study_area_km2 | number: '1.1-2') + ' km²' : '—' }}</td>
                  <td>{{ p.layer_count }}</td>
                  <td>{{ p.run_count }}</td>
                  <td class="muted">{{ p.updated_at | date: 'dd/MM/yyyy HH:mm' }}</td>
                  <td class="acts">
                    <button class="btn sm primary" (click)="open(p)">Ouvrir</button>
                    <button class="btn sm danger" (click)="remove(p)">Supprimer</button>
                  </td>
                </tr>
              }
            </tbody>
          </table>
        </div>
      }
    </div>
  `,
  styles: `
    .create { margin-bottom: 16px; }
    .fields { align-items: flex-end; } .grow { flex: 1; min-width: 200px; } .grow2 { flex: 2; min-width: 220px; }
    tr.active td { background: var(--blue-50); }
    .acts { white-space: nowrap; text-align: right; } .acts .btn { margin-left: 6px; }
    .chip.demo { background: var(--amber-50); color: var(--amber-700); margin-left: 6px; }
  `,
})
export class ProjectsComponent {
  private api = inject(ApiService);
  private fb = inject(FormBuilder);
  private router = inject(Router);
  private toast = inject(ToastService);
  ctx = inject(ProjectContextService);
  busy = signal(false);

  form = this.fb.nonNullable.group({
    name: ['', [Validators.required, Validators.maxLength(120)]],
    description: [''],
  });

  create(): void {
    this.form.markAllAsTouched();
    if (this.form.invalid) return;
    this.busy.set(true);
    this.api.createProject(this.form.getRawValue()).subscribe({
      next: (p) => {
        this.busy.set(false);
        this.form.reset();
        this.ctx.projects.update((all) => [p, ...all]);
        this.ctx.select(p);
        this.toast.success('Projet créé. Dessinez maintenant votre zone d’étude.');
        this.router.navigate(['/map']);
      },
      error: (e) => {
        this.busy.set(false);
        this.toast.error(errorMessage(e));
      },
    });
  }

  demo(): void {
    this.busy.set(true);
    this.api.demoProject().subscribe({
      next: (p) => {
        this.busy.set(false);
        this.ctx.projects.update((all) => [p, ...all]);
        this.ctx.select(p);
        this.toast.success('Projet de démonstration créé (données synthétiques).');
      },
      error: (e) => {
        this.busy.set(false);
        this.toast.error(errorMessage(e));
      },
    });
  }

  open(p: Project): void {
    this.ctx.select(p);
    this.router.navigate(['/map']);
  }

  remove(p: Project): void {
    if (!confirm(`Supprimer définitivement « ${p.name} » ? Couches, analyses, rapports et fichiers associés seront effacés.`)) return;
    this.api.deleteProject(p.id).subscribe({
      next: () => {
        this.toast.success('Projet supprimé.');
        if (this.ctx.activeId() === p.id) this.ctx.active.set(null);
        this.ctx.loadProjects();
      },
      error: (e) => this.toast.error(errorMessage(e)),
    });
  }
}
