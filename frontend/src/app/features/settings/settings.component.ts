import { DatePipe, JsonPipe } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { ApiService } from '../../core/api.service';
import { AuthService } from '../../core/auth.service';
import { errorMessage } from '../../core/http';
import { User } from '../../core/models';
import { ToastService } from '../../shared/toast';

@Component({
  selector: 'app-settings',
  imports: [DatePipe, JsonPipe],
  template: `
    <div class="page">
      <div class="page-head"><div><h1>Paramètres</h1><p>Compte, état des services et administration.</p></div></div>
      <div class="grid cols-2">
        <section class="card">
          <h2>Mon compte</h2>
          <table class="table"><tbody>
            <tr><th>E-mail</th><td>{{ auth.user()?.email }}</td></tr>
            <tr><th>Nom</th><td>{{ auth.user()?.full_name || '—' }}</td></tr>
            <tr><th>Rôle</th><td>{{ auth.user()?.role }}</td></tr>
            <tr><th>Créé le</th><td>{{ auth.user()?.created_at | date: 'dd/MM/yyyy' }}</td></tr>
          </tbody></table>
          <p class="muted">Session JWT d'une durée limitée, renouvelée automatiquement pendant l'utilisation.</p>
        </section>
        <section class="card">
          <h2>État de l'API</h2>
          @if (health(); as h) {
            <p><span class="badge" [class.succeeded]="h.status === 'ok'" [class.failed]="h.status !== 'ok'">{{ h.status }}</span>
              Base : {{ h.database.dialect }} {{ h.database.postgis ? '· PostGIS ' + h.database.postgis : '' }}</p>
          } @else { <p class="muted">Vérification…</p> }
          <p class="muted">Sources ouvertes : fonds OpenStreetMap, Sentinel-2 L2A via STAC (Earth Search), géocodage Nominatim.</p>
        </section>
      </div>

      @if (auth.isAdmin()) {
        <h2 class="mt">Administration</h2>
        <div class="grid cols-2">
          <section class="card">
            <h3>Services et limites</h3>
            @if (status(); as s) {
              <table class="table"><tbody>
                <tr><th>Base de données</th><td>{{ s.database.ok ? 'OK' : 'KO' }} ({{ s.database.dialect }})</td></tr>
                <tr><th>LLM</th><td>{{ s.llm.mode }} {{ s.llm.model ? '· ' + s.llm.model : '' }}</td></tr>
                <tr><th>Traitements</th><td>{{ s.jobs | json }}</td></tr>
                <tr><th>Limites</th><td><code>{{ s.limits | json }}</code></td></tr>
                <tr><th>Sources</th><td>{{ s.sources.stac || 'satellite désactivé' }}</td></tr>
              </tbody></table>
              <p class="muted">Les limites se modifient via les variables d'environnement du serveur (.env).</p>
            }
          </section>
          <section class="card">
            <h3>Utilisateurs</h3>
            <table class="table">
              <thead><tr><th>E-mail</th><th>Rôle</th><th>Actif</th><th></th></tr></thead>
              <tbody>
                @for (u of users(); track u.id) {
                  <tr>
                    <td>{{ u.email }}</td><td>{{ u.role }}</td><td>{{ u.is_active ? 'oui' : 'non' }}</td>
                    <td class="acts">
                      @if (u.id !== auth.user()?.id) {
                        <button class="btn sm ghost" (click)="patch(u, { role: u.role === 'admin' ? 'user' : 'admin' })">
                          {{ u.role === 'admin' ? 'Rétrograder' : 'Promouvoir' }}</button>
                        <button class="btn sm ghost" (click)="patch(u, { is_active: !u.is_active })">
                          {{ u.is_active ? 'Désactiver' : 'Activer' }}</button>
                      }
                    </td>
                  </tr>
                }
              </tbody>
            </table>
          </section>
        </div>
        <section class="card mt">
          <h3>Journal d'audit (100 derniers)</h3>
          <div class="audit">
            <table class="table">
              <thead><tr><th>Date</th><th>Action</th><th>Cible</th><th>Utilisateur</th></tr></thead>
              <tbody>
                @for (a of audit(); track a.id) {
                  <tr><td class="muted">{{ a.created_at | date: 'dd/MM HH:mm:ss' }}</td><td>{{ a.action }}</td>
                    <td>{{ a.target_type }} {{ a.target_id?.slice(0, 8) }}</td><td class="muted">{{ a.user_id?.slice(0, 8) || '—' }}</td></tr>
                }
              </tbody>
            </table>
          </div>
        </section>
      }
    </div>
  `,
  styles: `.mt { margin-top: 20px; } .table th { width: 160px; } .audit { max-height: 420px; overflow: auto; }
    .acts { white-space: nowrap; } code { font-size: 12px; white-space: pre-wrap; }`,
})
export class SettingsComponent implements OnInit {
  private api = inject(ApiService);
  private toast = inject(ToastService);
  auth = inject(AuthService);
  health = signal<any | null>(null);
  status = signal<any | null>(null);
  users = signal<User[]>([]);
  audit = signal<any[]>([]);

  ngOnInit(): void {
    this.api.health().subscribe((h) => this.health.set(h));
    if (this.auth.isAdmin()) {
      this.api.adminStatus().subscribe((s) => this.status.set(s));
      this.api.adminUsers().subscribe((u) => this.users.set(u));
      this.api.adminAudit().subscribe((a) => this.audit.set(a));
    }
  }

  patch(u: User, body: { role?: string; is_active?: boolean }): void {
    this.api.adminPatchUser(u.id, body).subscribe({
      next: (nu) => this.users.update((all) => all.map((x) => (x.id === nu.id ? nu : x))),
      error: (e) => this.toast.error(errorMessage(e)),
    });
  }
}
