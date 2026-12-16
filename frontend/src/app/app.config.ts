import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { ApplicationConfig, ErrorHandler, Injectable, inject, provideBrowserGlobalErrorListeners } from '@angular/core';
import { provideRouter, withComponentInputBinding } from '@angular/router';

import { routes } from './app.routes';
import { authInterceptor } from './core/http';
import { ToastService } from './shared/toast';

/** Gestion centralisée des erreurs non capturées : journalisation + message discret. */
@Injectable()
class AppErrorHandler implements ErrorHandler {
  private toast = inject(ToastService);
  handleError(error: unknown): void {
    console.error(error);
    this.toast.error('Une erreur inattendue est survenue dans l’interface.');
  }
}

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    provideRouter(routes, withComponentInputBinding()),
    provideHttpClient(withInterceptors([authInterceptor])),
    { provide: ErrorHandler, useClass: AppErrorHandler },
  ],
};
