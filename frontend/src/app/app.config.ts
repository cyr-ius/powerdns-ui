import { provideHttpClient, withInterceptors } from '@angular/common/http';
import {
  ApplicationConfig,
  inject,
  provideAppInitializer,
  provideZonelessChangeDetection,
} from '@angular/core';
import { provideRouter } from '@angular/router';
import { provideTranslateHttpLoader } from '@ngx-translate/http-loader';
import { provideTranslateService } from '@ngx-translate/core';
import { routes } from './app.routes';
import { authInterceptor } from './core/interceptors/auth.interceptor';
import { AuthService } from './core/services/auth.service';
import { BackendStatusService } from './core/services/backend-status.service';

export const appConfig: ApplicationConfig = {
  providers: [
    provideZonelessChangeDetection(),
    provideRouter(routes),
    provideHttpClient(withInterceptors([authInterceptor])),
    // Probe the backend, then restore the session from the HttpOnly cookie
    // before routing/guards run. A backend down shows the "unavailable" page.
    provideAppInitializer(() => {
      const backend = inject(BackendStatusService);
      const auth = inject(AuthService);
      return backend.probe().then(available => (available ? auth.bootstrap() : undefined));
    }),
    provideTranslateService({ lang: 'en' }),
    provideTranslateHttpLoader({ prefix: '/i18n/', suffix: '.json' }),
  ],
};
