import { Component, ElementRef, effect, inject, input, output, signal, viewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ApiService } from '../../core/api.service';
import { errorMessage } from '../../core/http';
import { AgentResponse, ChatMessage } from '../../core/models';
import { ProjectContextService } from '../../core/project-context.service';

const EXAMPLES = [
  'Quelle est la superficie de la zone sélectionnée ?',
  'Montre les bâtiments situés à moins de 500 mètres de la route.',
  'Calcule le NDVI de cette zone.',
  'Compare les deux périodes et affiche les changements potentiels.',
  'Évalue la susceptibilité aux inondations avec les données disponibles.',
  'Explique pourquoi cette zone est classée comme élevée.',
  'Génère un rapport de cette analyse.',
];

/** Chat GeoAgent : affiche étapes, faits calculés, sources, hypothèses, avertissements et données manquantes. */
@Component({
  selector: 'app-chat',
  imports: [FormsModule],
  template: `
    <div class="chat">
      <div class="msgs" #scroller>
        @if (!messages().length) {
          <div class="intro">
            <strong>GeoAgent</strong>
            <p>Je planifie les analyses, j'appelle des outils SIG déterministes et j'explique les résultats.
              Je ne fabrique jamais de chiffres : sans données, je vous dis ce qui manque.</p>
            <div class="examples">
              @for (e of examples; track e) { <button class="ex" (click)="send(e)">{{ e }}</button> }
            </div>
          </div>
        }
        @for (m of messages(); track m.id) {
          @if (m.role === 'user') {
            <div class="bubble user">{{ m.content }}</div>
          } @else {
            @let r = meta(m);
            <div class="bubble bot" [class.clar]="r?.kind === 'clarification'">
              <div class="text">{{ m.content }}</div>
              @if (r) {
                @if (r.explanation) { <p class="expl">{{ r.explanation }}</p> }
                @if (r.steps.length) {
                  <details class="steps">
                    <summary>Étapes réalisées ({{ r.steps.length }})</summary>
                    <ol>
                      @for (s of r.steps; track $index) {
                        <li><span class="badge" [class]="s.status">{{ s.status }}</span> <b>{{ s.agent }}</b> — {{ s.action }}
                          @if (s.detail) { <span class="muted">· {{ s.detail }}</span> }</li>
                      }
                    </ol>
                  </details>
                }
                @if (r.sources.length) {
                  <div class="block"><b>Sources :</b>
                    @for (s of r.sources; track $index) {
                      <span class="chip" [class.synth]="s.synthetic">{{ s.name }}{{ s.date ? ' · ' + s.date : '' }}{{ s.synthetic ? ' · synthétique' : '' }}</span>
                    }
                  </div>
                }
                @if (r.assumptions.length) {
                  <div class="block"><b>Hypothèses :</b> {{ r.assumptions.join(' ') }}</div>
                }
                @for (w of r.warnings; track $index) { <div class="alert warn sm">{{ w }}</div> }
                @if (r.recommendations.length) {
                  <div class="block"><b>Pistes (à valider par un expert) :</b>
                    <ul>@for (x of r.recommendations; track $index) { <li>{{ x }}</li> }</ul>
                  </div>
                }
                <div class="actions">
                  @if (r.output_layer_ids.length) {
                    <button class="btn sm" (click)="showLayers.emit(r.output_layer_ids.slice(0, 1))">Afficher sur la carte</button>
                  }
                  @if (r.report_id) {
                    <button class="btn sm primary" (click)="downloadReport(r.report_id)">Télécharger le rapport PDF</button>
                  }
                  <span class="muted meta">{{ r.planner }}{{ r.duration_s !== undefined ? ' · ' + r.duration_s + ' s' : '' }}</span>
                </div>
              }
            </div>
          }
        }
        @if (busy()) {
          <div class="bubble bot thinking"><span class="spinner"></span> Planification et exécution des outils…</div>
        }
      </div>
      @if (error()) { <div class="alert error">{{ error() }}</div> }
      <form class="composer" (ngSubmit)="send(draft)">
        <textarea [(ngModel)]="draft" name="draft" rows="2" maxlength="4000" placeholder="Posez une question sur la zone sélectionnée…"
          (keydown.enter)="onEnter($event)" [disabled]="!ctx.activeId()" aria-label="Message à GeoAgent"></textarea>
        <button class="btn primary" [disabled]="busy() || !draft.trim() || !ctx.activeId()">Envoyer</button>
      </form>
      @if (!ctx.activeId()) { <p class="muted">Sélectionnez ou créez un projet pour discuter avec GeoAgent.</p> }
    </div>
  `,
  styles: `
    :host { display: block; height: 100%; }
    .chat { display: flex; flex-direction: column; height: 100%; gap: 8px; }
    .msgs { flex: 1; overflow: auto; display: flex; flex-direction: column; gap: 10px; padding: 4px 2px; }
    .intro { background: var(--surface-2); border-radius: 12px; padding: 14px; font-size: 14px; }
    .intro p { margin: 6px 0 10px; color: var(--text-2); }
    .examples { display: flex; flex-direction: column; gap: 6px; }
    .ex { text-align: left; border: 1px solid var(--border); background: #fff; border-radius: 8px; padding: 7px 10px;
      font: inherit; font-size: 13px; cursor: pointer; color: var(--navy-700); }
    .ex:hover { background: var(--blue-50); }
    .bubble { border-radius: 12px; padding: 10px 12px; font-size: 14px; line-height: 1.5; max-width: 100%; }
    .user { align-self: flex-end; background: var(--blue-700); color: #fff; max-width: 85%; white-space: pre-wrap; }
    .bot { background: #fff; border: 1px solid var(--border); }
    .bot.clar { border-color: #f0c36d; background: #fffaf0; }
    .text { white-space: pre-wrap; }
    .expl { margin: 8px 0 0; font-style: italic; color: var(--text-2); }
    .steps { margin-top: 8px; font-size: 13px; } .steps ol { margin: 6px 0 0; padding-left: 18px; }
    .steps li { margin: 3px 0; }
    .block { margin-top: 8px; font-size: 13px; } .block ul { margin: 4px 0 0; padding-left: 18px; }
    .chip { margin: 2px 4px 0 0; } .chip.synth { background: var(--amber-50); color: var(--amber-700); }
    .alert.sm { margin-top: 6px; padding: 6px 10px; font-size: 13px; }
    .actions { display: flex; gap: 8px; align-items: center; margin-top: 10px; flex-wrap: wrap; }
    .meta { margin-left: auto; font-size: 11px; }
    .thinking { display: flex; gap: 8px; align-items: center; color: var(--text-2); }
    .composer { display: flex; gap: 8px; align-items: flex-end; }
    .composer textarea { flex: 1; }
  `,
})
export class ChatComponent {
  private api = inject(ApiService);
  ctx = inject(ProjectContextService);
  private scroller = viewChild<ElementRef<HTMLDivElement>>('scroller');

  conversationId = input<string | null>(null);
  /** Incrémenter pour démarrer une nouvelle conversation. */
  resetKey = input(0);
  showLayers = output<string[]>();
  conversationStarted = output<string>();

  messages = signal<ChatMessage[]>([]);
  busy = signal(false);
  error = signal<string | null>(null);
  draft = '';
  examples = EXAMPLES;
  private convId: string | null = null;
  private loadedFor: string | null = null;
  private lastReset = 0;

  constructor() {
    effect(() => {
      const pid = this.ctx.activeId();
      const cid = this.conversationId();
      const reset = this.resetKey();
      if (cid && cid !== this.convId) this.loadConversation(cid);
      else if (!cid && (pid !== this.loadedFor || reset !== this.lastReset)) {
        this.lastReset = reset;
        this.loadedFor = pid;
        this.convId = null;
        this.messages.set([]);
      }
    });
  }

  meta(m: ChatMessage): AgentResponse | null {
    const t = m.tool_metadata as AgentResponse;
    return t && 'kind' in t ? t : null;
  }

  onEnter(ev: Event): void {
    const k = ev as KeyboardEvent;
    if (!k.shiftKey) {
      k.preventDefault();
      this.send(this.draft);
    }
  }

  send(text: string): void {
    const pid = this.ctx.activeId();
    const msg = text.trim();
    if (!pid || !msg || this.busy()) return;
    this.draft = '';
    this.error.set(null);
    this.messages.update((all) => [...all, {
      id: 'local-' + Date.now(), role: 'user', content: msg, tool_metadata: {}, created_at: new Date().toISOString(),
    }]);
    this.busy.set(true);
    this.scrollSoon();
    this.api.chat(pid, msg, this.convId).subscribe({
      next: (res) => {
        if (!this.convId) this.conversationStarted.emit(res.conversation_id);
        this.convId = res.conversation_id;
        this.messages.update((all) => [...all, res.message]);
        this.busy.set(false);
        const meta = this.meta(res.message);
        if (meta?.run_ids.length || meta?.report_id) {
          this.ctx.refreshLayers();
          this.ctx.refreshProject();
        }
        if (meta?.output_layer_ids.length) this.showLayers.emit(meta.output_layer_ids.slice(0, 1));
        this.scrollSoon();
      },
      error: (e) => {
        this.error.set(errorMessage(e));
        this.busy.set(false);
      },
    });
  }

  downloadReport(id: string): void {
    this.api.download(`/api/v1/reports/${id}/download`, `geoagent-rapport-${id.slice(0, 8)}.pdf`);
  }

  private loadConversation(id: string): void {
    this.convId = id;
    this.api.conversation(id).subscribe({
      next: (c) => {
        this.messages.set(c.messages);
        this.scrollSoon();
      },
      error: (e) => this.error.set(errorMessage(e)),
    });
  }

  private scrollSoon(): void {
    setTimeout(() => {
      const el = this.scroller()?.nativeElement;
      if (el) el.scrollTop = el.scrollHeight;
    }, 30);
  }
}
