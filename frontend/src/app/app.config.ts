import {
  ApplicationConfig,
  inject,
  provideAppInitializer,
  provideBrowserGlobalErrorListeners,
} from '@angular/core';
import { provideHttpClient, withInterceptors } from '@angular/common/http';
import { provideRouter } from '@angular/router';

import { routes } from './app.routes';
import { authInterceptor } from './core/auth.interceptor';
import { ConfigService } from './core/config.service';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    // Load /config.json and configure Amplify before the app bootstraps.
    provideAppInitializer(() => inject(ConfigService).load()),
    provideHttpClient(withInterceptors([authInterceptor])),
    provideRouter(routes),
  ],
};
