import { Component, Injectable, inject, signal } from '@angular/core';

export interface Toast {
  id: number;
  kind: 'success' | 'error' | 'info';
  text: string;
}

@Injectable({ providedIn: 'root' })
export class ToastService {
  readonly toasts = signal<Toast[]>([]);
  private seq = 0;

  show(text: string, kind: Toast['kind'] = 'info', ms = 4500): void {
    const t = { id: ++this.seq, kind, text };
    this.toasts.update((all) => [...all, t]);
    setTimeout(() => this.dismiss(t.id), ms);
  }
  success(text: string): void {
    this.show(text, 'success');
  }
  error(text: string): void {
    this.show(text, 'error', 7000);
  }
  dismiss(id: number): void {
    this.toasts.update((all) => all.filter((t) => t.id !== id));
  }
}

@Component({
  selector: 'app-toasts',
  template: `
    <div class="toasts" aria-live="polite">
      @for (t of toast.toasts(); track t.id) {
        <div class="toast" [class]="t.kind" role="status" (click)="toast.dismiss(t.id)">{{ t.text }}</div>
      }
    </div>
  `,
  styles: `
    .toasts { position: fixed; right: 20px; bottom: 20px; display: flex; flex-direction: column; gap: 8px; z-index: 5000; }
    .toast { min-width: 260px; max-width: 420px; padding: 12px 16px; border-radius: 10px; color: #fff; cursor: pointer;
      box-shadow: 0 6px 20px rgb(0 0 0 / .18); font-size: 14px; animation: in .2s ease-out; }
    .success { background: var(--green-700); } .error { background: var(--red-700); } .info { background: var(--navy-700); }
    @keyframes in { from { transform: translateY(8px); opacity: 0; } }
  `,
})
export class ToastsComponent {
  toast = inject(ToastService);
}
