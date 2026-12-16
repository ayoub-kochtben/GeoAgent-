import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Observable, tap } from 'rxjs';
import { TokenResponse, User } from './models';

const TOKEN_KEY = 'geoagent.token';
const EXP_KEY = 'geoagent.token.exp';

/** Session JWT. Le jeton est renouvelé (POST /auth/refresh) quand il expire dans moins de 10 minutes. */
@Injectable({ providedIn: 'root' })
export class AuthService {
  private http = inject(HttpClient);
  private router = inject(Router);

  readonly user = signal<User | null>(null);
  readonly isAuthenticated = computed(() => this.user() !== null);
  readonly isAdmin = computed(() => this.user()?.role === 'admin');

  get token(): string | null {
    const exp = Number(localStorage.getItem(EXP_KEY) ?? 0);
    if (exp && Date.now() > exp) {
      this.clear();
      return null;
    }
    return localStorage.getItem(TOKEN_KEY);
  }

  login(email: string, password: string): Observable<TokenResponse> {
    return this.http.post<TokenResponse>('/api/v1/auth/login', { email, password }).pipe(tap((r) => this.store(r)));
  }

  register(email: string, password: string, full_name: string): Observable<TokenResponse> {
    return this.http
      .post<TokenResponse>('/api/v1/auth/register', { email, password, full_name })
      .pipe(tap((r) => this.store(r)));
  }

  /** Restaure la session au démarrage (appelée par le guard). */
  restore(): Observable<User> {
    return this.http.get<User>('/api/v1/auth/me').pipe(
      tap((u) => {
        this.user.set(u);
        this.maybeRefresh();
      }),
    );
  }

  maybeRefresh(): void {
    const exp = Number(localStorage.getItem(EXP_KEY) ?? 0);
    if (exp && exp - Date.now() < 10 * 60 * 1000) {
      this.http.post<TokenResponse>('/api/v1/auth/refresh', {}).subscribe({ next: (r) => this.store(r) });
    }
  }

  logout(): void {
    this.clear();
    this.router.navigate(['/login']);
  }

  clear(): void {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(EXP_KEY);
    this.user.set(null);
  }

  private store(r: TokenResponse): void {
    localStorage.setItem(TOKEN_KEY, r.access_token);
    localStorage.setItem(EXP_KEY, String(Date.now() + r.expires_in * 1000));
    this.user.set(r.user);
  }
}
