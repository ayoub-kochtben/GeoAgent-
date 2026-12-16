import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { AuthPageComponent } from './auth/auth-page.component';
import { ChatComponent } from './assistant/chat.component';
import { UploadDialogComponent } from './projects/upload-dialog.component';
import { ProjectContextService } from '../core/project-context.service';

function providers() {
  return [provideRouter([]), provideHttpClient(), provideHttpClientTesting()];
}

describe('Formulaire de connexion', () => {
  beforeEach(() => TestBed.configureTestingModule({ providers: providers() }));

  it('refuse un e-mail invalide sans appeler l’API', () => {
    const f = TestBed.createComponent(AuthPageComponent);
    f.detectChanges();
    f.componentInstance.form.setValue({ full_name: '', email: 'pas-un-email', password: 'Secret123' });
    f.componentInstance.submit();
    TestBed.inject(HttpTestingController).expectNone('/api/v1/auth/login');
  });

  it('envoie les identifiants valides', () => {
    const f = TestBed.createComponent(AuthPageComponent);
    f.detectChanges();
    f.componentInstance.form.setValue({ full_name: '', email: 'a@b.com', password: 'Secret123' });
    f.componentInstance.submit();
    const req = TestBed.inject(HttpTestingController).expectOne('/api/v1/auth/login');
    expect(req.request.body).toEqual({ email: 'a@b.com', password: 'Secret123' });
  });
});

describe('Import de couche (aperçu puis validation)', () => {
  beforeEach(() => TestBed.configureTestingModule({ providers: providers() }));

  it('demande un aperçu avant d’autoriser l’import', () => {
    const f = TestBed.createComponent(UploadDialogComponent);
    f.componentRef.setInput('projectId', 'p1');
    f.detectChanges();
    const http = TestBed.inject(HttpTestingController);
    const file = new File(['{}'], 'batiments.geojson');
    f.componentInstance.pick({ target: { files: [file] } } as unknown as Event);
    http.expectOne('/api/v1/projects/p1/layers/preview').flush({
      layer_type: 'vector', name: 'batiments', crs: 'EPSG:4326', bounds: [10, 34, 11, 35], feature_count: 3,
      geometry_types: ['Polygon'], warnings: ['1 géométrie réparée'], metadata: {}, suggested_role: 'buildings', preview: null,
    });
    f.detectChanges();
    expect(f.componentInstance.role).toBe('buildings');
    expect(f.nativeElement.textContent).toContain('1 géométrie réparée');
    f.componentInstance.confirm();
    const up = http.expectOne('/api/v1/projects/p1/layers/upload');
    expect((up.request.body as FormData).get('role')).toBe('buildings');
  });

  it('affiche l’erreur de validation du serveur', () => {
    const f = TestBed.createComponent(UploadDialogComponent);
    f.componentRef.setInput('projectId', 'p1');
    f.detectChanges();
    f.componentInstance.pick({ target: { files: [new File(['x'], 'evil.zip')] } } as unknown as Event);
    TestBed.inject(HttpTestingController).expectOne('/api/v1/projects/p1/layers/preview')
      .flush({ detail: 'Chemin dangereux détecté dans l’archive (ZIP Slip).' }, { status: 422, statusText: 'Unprocessable' });
    f.detectChanges();
    expect(f.nativeElement.textContent).toContain('ZIP Slip');
  });
});

describe('Chat GeoAgent', () => {
  beforeEach(() => TestBed.configureTestingModule({ providers: providers() }));

  it('affiche faits, sources synthétiques, données manquantes et avertissements', () => {
    const ctx = TestBed.inject(ProjectContextService);
    ctx.active.set({ id: 'p1', name: 'P', description: '', crs: 'EPSG:4326', is_demo: true, study_area: null,
      study_area_km2: null, layer_count: 0, run_count: 0, created_at: '', updated_at: '' });
    const f = TestBed.createComponent(ChatComponent);
    f.detectChanges();
    f.componentInstance.send('Évalue la susceptibilité aux inondations');
    const http = TestBed.inject(HttpTestingController);
    const req = http.expectOne('/api/v1/projects/p1/assistant/chat');
    expect(req.request.body.message).toBe('Évalue la susceptibilité aux inondations');
    req.flush({ conversation_id: 'c1', message: { id: 'm2', role: 'assistant', content: 'Je n’ai pas pu produire de résultat.',
      created_at: '', tool_metadata: {
        text: '', kind: 'missing', steps: [{ agent: 'Agent données géospatiales', action: 'vérification', status: 'failed', detail: '' }],
        facts: [], sources: [{ name: 'Oued', synthetic: true }], warnings: ['Données synthétiques de démonstration.'],
        missing_data: ['Donnée manquante : MNT.'], assumptions: [], recommendations: [], output_layer_ids: [], run_ids: [],
        report_id: null } } });
    f.detectChanges();
    const text = f.nativeElement.textContent as string;
    expect(text).toContain('Je n’ai pas pu produire de résultat.');
    expect(text).toContain('synthétique');
    expect(text).toContain('Données synthétiques de démonstration.');
    expect(text).toContain('Étapes réalisées (1)');
  });
});
