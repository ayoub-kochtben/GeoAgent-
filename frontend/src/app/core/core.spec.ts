import { HttpErrorResponse, provideHttpClient, withInterceptors } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { ApiService } from './api.service';
import { AuthService } from './auth.service';
import { authInterceptor, errorMessage } from './http';
import { ProjectContextService } from './project-context.service';

function setup() {
  TestBed.configureTestingModule({
    providers: [provideRouter([{ path: 'login', children: [] }]), provideHttpClient(withInterceptors([authInterceptor])), provideHttpClientTesting()],
  });
  return { http: TestBed.inject(HttpTestingController), auth: TestBed.inject(AuthService), api: TestBed.inject(ApiService) };
}

const tokenResponse = {
  access_token: 'jwt-token', token_type: 'bearer', expires_in: 3600,
  user: { id: 'u1', email: 'a@b.com', full_name: 'A', role: 'user', is_active: true, created_at: '' },
};

describe('errorMessage', () => {
  it('extrait le détail de l’API', () => {
    expect(errorMessage(new HttpErrorResponse({ status: 422, error: { detail: 'Zone invalide.' } }))).toBe('Zone invalide.');
  });
  it('signale un serveur injoignable', () => {
    expect(errorMessage(new HttpErrorResponse({ status: 0 }))).toContain('injoignable');
  });
  it('masque les erreurs 500', () => {
    expect(errorMessage(new HttpErrorResponse({ status: 503, error: 'boom' }))).toContain('Erreur serveur');
  });
});

describe('AuthService + intercepteur', () => {
  beforeEach(() => localStorage.clear());

  it('stocke le jeton à la connexion et l’ajoute aux appels API', () => {
    const { http, auth, api } = setup();
    auth.login('a@b.com', 'Secret123').subscribe();
    http.expectOne('/api/v1/auth/login').flush(tokenResponse);
    expect(auth.isAuthenticated()).toBe(true);
    expect(auth.token).toBe('jwt-token');

    api.projects().subscribe();
    const req = http.expectOne((r) => r.url === '/api/v1/projects');
    expect(req.request.headers.get('Authorization')).toBe('Bearer jwt-token');
    req.flush({ items: [], total: 0, page: 1, size: 50 });
    http.verify();
  });

  it('déconnecte sur 401', () => {
    const { http, auth, api } = setup();
    auth.login('a@b.com', 'Secret123').subscribe();
    http.expectOne('/api/v1/auth/login').flush(tokenResponse);
    api.projects().subscribe({ error: () => undefined });
    http.expectOne((r) => r.url === '/api/v1/projects').flush({ detail: 'expired' }, { status: 401, statusText: 'Unauthorized' });
    expect(auth.isAuthenticated()).toBe(false);
    expect(auth.token).toBeNull();
  });

  it('ignore un jeton expiré', () => {
    setup();
    localStorage.setItem('geoagent.token', 'old');
    localStorage.setItem('geoagent.token.exp', String(Date.now() - 1000));
    expect(TestBed.inject(AuthService).token).toBeNull();
  });
});

describe('ApiService', () => {
  it('envoie les fichiers en multipart avec les options', () => {
    const { http, api } = setup();
    const file = new File(['{"type":"FeatureCollection","features":[]}'], 'zone.geojson');
    api.upload('p1', file, { role: 'buildings', crs: 'EPSG:4326', repair: true }).subscribe();
    const req = http.expectOne('/api/v1/projects/p1/layers/upload');
    const body = req.request.body as FormData;
    expect(body.get('role')).toBe('buildings');
    expect(body.get('crs')).toBe('EPSG:4326');
    expect(body.get('repair')).toBe('true');
    expect((body.get('file') as File).name).toBe('zone.geojson');
    req.flush({});
  });

  it('lance une analyse sur la bonne route', () => {
    const { http, api } = setup();
    api.startAnalysis('p1', 'flood-susceptibility', { dem_layer_id: 'd' }).subscribe();
    const req = http.expectOne('/api/v1/projects/p1/analysis/flood-susceptibility');
    expect(req.request.method).toBe('POST');
    expect(req.request.body).toEqual({ dem_layer_id: 'd' });
    req.flush({});
  });
});

describe('ProjectContextService', () => {
  it('gère la visibilité des couches', () => {
    setup();
    const ctx = TestBed.inject(ProjectContextService);
    ctx.toggle('a');
    ctx.show(['b', 'c']);
    expect([...ctx.visible()].sort()).toEqual(['a', 'b', 'c']);
    ctx.toggle('a');
    expect(ctx.visible().has('a')).toBe(false);
  });

  it('sélectionne le projet mémorisé et charge ses couches', () => {
    const { http } = setup();
    localStorage.setItem('geoagent.activeProject', 'p2');
    const ctx = TestBed.inject(ProjectContextService);
    ctx.loadProjects();
    const p = (id: string) => ({ id, name: id, description: '', crs: 'EPSG:4326', is_demo: false, study_area: null,
      study_area_km2: null, layer_count: 0, run_count: 0, created_at: '', updated_at: '' });
    http.expectOne((r) => r.url === '/api/v1/projects').flush({ items: [p('p1'), p('p2')], total: 2, page: 1, size: 50 });
    expect(ctx.activeId()).toBe('p2');
    http.expectOne('/api/v1/projects/p2/layers').flush([
      { id: 'l1', layer_type: 'vector', role: 'roads' }, { id: 'l2', layer_type: 'raster', role: 'dem' },
    ]);
    expect(ctx.layers().length).toBe(2);
    expect(ctx.visible().has('l1')).toBe(true); // vecteurs affichés par défaut
    expect(ctx.visible().has('l2')).toBe(false);
  });
});
