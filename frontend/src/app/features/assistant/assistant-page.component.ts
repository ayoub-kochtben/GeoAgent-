import { DatePipe } from '@angular/common';
import { Component, effect, inject, signal } from '@angular/core';
import { ApiService } from '../../core/api.service';
import { ProjectContextService } from '../../core/project-context.service';
import { GeoMapComponent } from '../../shared/geo-map.component';
import { ChatComponent } from './chat.component';

@Component({
  selector: 'app-assistant-page',
  imports: [ChatComponent, GeoMapComponent, DatePipe],
  template: `
    <div class="assistant">
      <aside class="history">
        <button class="btn primary sm full" (click)="newConversation()">+ Nouvelle conversation</button>
        <h3>Historique</h3>
        @for (c of conversations(); track c.id) {
          <button class="conv" [class.on]="c.id === selected()" (click)="selected.set(c.id)">
            <span>{{ c.title }}</span><span class="muted">{{ c.created_at | date: 'dd/MM HH:mm' }}</span>
          </button>
        } @empty { <p class="muted">Aucune conversation pour ce projet.</p> }
        <div class="note muted">
          Le LLM orchestre les outils et explique ; tous les chiffres viennent de calculs SIG déterministes.
          Les textes importés et vos messages sont traités comme des données, jamais comme des instructions système.
        </div>
      </aside>
      <section class="chatcol">
        <app-chat [conversationId]="selected()" [resetKey]="resetKey()" (showLayers)="show($event)" (conversationStarted)="started($event)" />
      </section>
      <section class="mapcol">
        <app-geo-map [zone]="ctx.active()?.study_area ?? null" [layers]="ctx.layers()" [visibleIds]="ctx.visible()" />
      </section>
    </div>
  `,
  styles: `
    .assistant { display: grid; grid-template-columns: 260px minmax(380px, 1fr) 1fr; height: 100%; min-height: 0; }
    .history { border-right: 1px solid var(--border); background: var(--surface); padding: 14px; overflow: auto;
      display: flex; flex-direction: column; gap: 6px; }
    h3 { margin: 12px 0 4px; }
    .conv { display: flex; flex-direction: column; gap: 2px; text-align: left; border: 0; background: none; border-radius: 8px;
      padding: 8px; font: inherit; font-size: 13px; cursor: pointer; }
    .conv:hover { background: var(--surface-2); } .conv.on { background: var(--blue-50); }
    .note { margin-top: auto; font-size: 12px; line-height: 1.5; }
    .chatcol { padding: 16px; min-height: 0; background: var(--bg); }
    .mapcol { position: relative; border-left: 1px solid var(--border); }
    .mapcol app-geo-map { position: absolute; inset: 0; }
    @media (max-width: 1100px) { .assistant { grid-template-columns: 220px 1fr; } .mapcol { display: none; } }
  `,
})
export class AssistantPageComponent {
  private api = inject(ApiService);
  ctx = inject(ProjectContextService);
  conversations = signal<{ id: string; title: string; created_at: string; message_count: number }[]>([]);
  selected = signal<string | null>(null);
  resetKey = signal(0);

  constructor() {
    effect(() => {
      const pid = this.ctx.activeId();
      this.selected.set(null);
      if (pid) this.api.conversations(pid).subscribe((c) => this.conversations.set(c));
      else this.conversations.set([]);
    });
  }

  newConversation(): void {
    this.selected.set(null);
    this.resetKey.update((k) => k + 1);
  }

  started(id: string): void {
    const pid = this.ctx.activeId();
    if (pid) this.api.conversations(pid).subscribe((c) => this.conversations.set(c));
    this.selected.set(id);
  }

  show(ids: string[]): void {
    this.ctx.refreshLayers(ids);
  }
}
