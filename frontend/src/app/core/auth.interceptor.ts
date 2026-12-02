import { HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { from, switchMap } from 'rxjs';
import { getAccessToken } from './auth';
import { ConfigService } from './config.service';

/**
 * Adds `Authorization: Bearer <access token>` to requests aimed at our API only.
 * Uses the Cognito ACCESS token, never the ID token.
 */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const config = inject(ConfigService);
  if (!config.isApiUrl(req.url)) {
    return next(req);
  }
  return from(getAccessToken()).pipe(
    switchMap((token) =>
      next(token ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } }) : req),
    ),
  );
};
