import { TestBed } from '@angular/core/testing';
import { AnalysisRun } from '../core/models';
import { RunCardComponent, StateComponent } from './ui';

function run(partial: Partial<AnalysisRun>): AnalysisRun {
  return {
    id: 'r1', project_id: 'p1', analysis_type: 'vector', algorithm_version: '1.0.0', status: 'running', progress: 0.4,
    steps: [{ label: 'Traitement géométrique', at: '' }], parameters: {}, input_layer_ids: [], output_layer_ids: [],
    result: {}, warnings: [], error_message: null, created_at: '', started_at: null, completed_at: null,
    title: 'Analyse vectorielle — Surface', facts: [], ...partial,
  };
}

function render(r: AnalysisRun): HTMLElement {
  const fixture = TestBed.createComponent(RunCardComponent);
  fixture.componentRef.setInput('run', r);
  fixture.detectChanges();
  return fixture.nativeElement as HTMLElement;
}

describe('RunCardComponent (états de traitement)', () => {
  it('affiche la progression et le bouton Annuler pendant le traitement', () => {
    const el = render(run({ status: 'running' }));
    expect(el.textContent).toContain('En cours');
    expect(el.textContent).toContain('Traitement géométrique');
    expect(el.querySelector('button')?.textContent).toContain('Annuler');
    expect((el.querySelector('.bar div') as HTMLElement).style.width).toBe('40%');
  });

  it('émet l’annulation', () => {
    const fixture = TestBed.createComponent(RunCardComponent);
    fixture.componentRef.setInput('run', run({ status: 'queued' }));
    fixture.detectChanges();
    let cancelled = '';
    fixture.componentInstance.cancel.subscribe((id: string) => (cancelled = id));
    (fixture.nativeElement.querySelector('button') as HTMLButtonElement).click();
    expect(cancelled).toBe('r1');
  });

  it('affiche les faits et les avertissements d’un résultat partiel', () => {
    const el = render(run({ status: 'succeeded', facts: ['Surface : 85,5 km².'], warnings: ['Aucun masque de nuages.'] }));
    expect(el.textContent).toContain('Terminé');
    expect(el.textContent).toContain('Surface : 85,5 km².');
    expect(el.textContent).toContain('Aucun masque de nuages.');
    expect(el.querySelector('button')).toBeNull();
  });

  it('affiche l’erreur et l’annulation', () => {
    expect(render(run({ status: 'failed', error_message: 'Donnée manquante : MNT.' })).textContent).toContain('Donnée manquante : MNT.');
    expect(render(run({ status: 'cancelled' })).textContent).toContain('Traitement annulé');
  });
});

describe('StateComponent', () => {
  it('affiche les états vide, chargement et erreur', () => {
    for (const kind of ['empty', 'loading', 'error'] as const) {
      const f = TestBed.createComponent(StateComponent);
      f.componentRef.setInput('kind', kind);
      f.componentRef.setInput('title', `état ${kind}`);
      f.detectChanges();
      expect(f.nativeElement.textContent).toContain(`état ${kind}`);
    }
  });
});
