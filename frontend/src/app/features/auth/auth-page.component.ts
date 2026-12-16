import { Component, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { AuthService } from '../../core/auth.service';
import { errorMessage } from '../../core/http';

@Component({
  selector: 'app-auth-page',
  imports: [ReactiveFormsModule, RouterLink],
  template: `
    <div class="auth">
      <section class="pitch">
        <div class="brand">◈ GeoAgent <b>AI</b></div>
        <h1>Intelligence territoriale, expliquée.</h1>
        <p>Sélectionnez une zone, lancez des analyses géospatiales et satellitaires, et interrogez un système
          multi-agents en langage naturel. Les calculs sont déterministes ; l'IA orchestre et explique.</p>
        <ul>
          <li>Carte interactive, import GeoJSON / GeoPackage / Shapefile / GeoTIFF</li>
          <li>Surfaces, distances, buffers, pente, NDVI, changements potentiels</li>
          <li>Susceptibilité indicative aux inondations, rapports PDF</li>
        </ul>
        <p class="small">Démonstration : Tunisie (Sfax), avec données synthétiques clairement identifiées.</p>
      </section>
      <section class="card form-card">
        <h2>{{ mode() === 'login' ? 'Connexion' : 'Créer un compte' }}</h2>
        <form [formGroup]="form" (ngSubmit)="submit()" novalidate>
          @if (mode() === 'register') {
            <label>Nom complet <input formControlName="full_name" autocomplete="name" /></label>
          }
          <label>E-mail
            <input type="email" formControlName="email" autocomplete="email" required />
            @if (form.controls.email.touched && form.controls.email.invalid) { <span class="field-err">E-mail invalide.</span> }
          </label>
          <label>Mot de passe
            <input type="password" formControlName="password" [attr.autocomplete]="mode() === 'login' ? 'current-password' : 'new-password'" required />
            @if (mode() === 'register' && form.controls.password.touched && form.controls.password.invalid) {
              <span class="field-err">8 caractères minimum, lettres et chiffres.</span>
            }
          </label>
          @if (error()) { <div class="alert error" role="alert">{{ error() }}</div> }
          <button class="btn primary full" [disabled]="busy()">
            {{ busy() ? 'Patientez…' : mode() === 'login' ? 'Se connecter' : 'Créer mon compte' }}
          </button>
        </form>
        <p class="switch">
          @if (mode() === 'login') { Pas de compte ? <a routerLink="/register">Créer un compte</a> }
          @else { Déjà inscrit ? <a routerLink="/login">Se connecter</a> }
        </p>
      </section>
    </div>
  `,
  styles: `
    .auth { min-height: 100vh; display: grid; grid-template-columns: 1.1fr 1fr; align-items: center; gap: 40px;
      padding: 40px 6vw; background: radial-gradient(1200px 600px at 10% 10%, #e3f0fb, transparent), var(--bg); }
    .brand { font-size: 22px; color: var(--navy-700); margin-bottom: 30px; } .brand b { color: var(--green-600); }
    h1 { font-size: 40px; line-height: 1.1; color: var(--navy-900); margin: 0 0 16px; }
    .pitch p { color: var(--text-2); font-size: 16px; line-height: 1.6; max-width: 520px; }
    .pitch ul { color: var(--text-2); line-height: 1.9; padding-left: 20px; }
    .small { font-size: 13px !important; }
    .form-card { max-width: 420px; width: 100%; justify-self: center; padding: 28px; }
    h2 { margin: 0 0 18px; }
    form { display: flex; flex-direction: column; gap: 14px; }
    .switch { text-align: center; font-size: 14px; margin: 16px 0 0; color: var(--text-2); }
    @media (max-width: 860px) { .auth { grid-template-columns: 1fr; } .pitch { display: none; } }
  `,
})
export class AuthPageComponent {
  private fb = inject(FormBuilder);
  private auth = inject(AuthService);
  private router = inject(Router);
  mode = signal<'login' | 'register'>(inject(ActivatedRoute).snapshot.data['mode'] ?? 'login');
  busy = signal(false);
  error = signal<string | null>(null);

  form = this.fb.nonNullable.group({
    full_name: [''],
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, Validators.minLength(8), Validators.pattern(/^(?=.*\d)(?=.*[A-Za-z]).+$/)]],
  });

  submit(): void {
    this.form.markAllAsTouched();
    const { email, password, full_name } = this.form.getRawValue();
    if (this.form.controls.email.invalid || !password || (this.mode() === 'register' && this.form.invalid)) return;
    this.busy.set(true);
    this.error.set(null);
    const req = this.mode() === 'login' ? this.auth.login(email, password) : this.auth.register(email, password, full_name);
    req.subscribe({
      next: () => this.router.navigate(['/dashboard']),
      error: (e) => {
        this.error.set(errorMessage(e));
        this.busy.set(false);
      },
    });
  }
}
