import { HttpErrorResponse, HttpInterceptorFn } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { signOut } from 'aws-amplify/auth';
import { catchError, from, switchMap, throwError } from 'rxjs';
import { getAccessToken } from './auth';
import { ConfigService } from './config.service';

/**
 * Adds `Authorization: Bearer <access token>` to requests aimed at our API only.
 * Uses the Cognito ACCESS token, never the ID token.
 * On a 401 from the API, signs the user out and sends them to /login.
 */
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const config = inject(ConfigService);
  if (!config.isApiUrl(req.url)) {
    return next(req);
  }
  const router = inject(Router);
  return from(getAccessToken()).pipe(
    switchMap((token) =>
      next(token ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } }) : req),
    ),
    catchError((err: unknown) => {
      if (err instanceof HttpErrorResponse && err.status === 401) {
        void signOut()
          .catch(() => undefined)
          .finally(() => router.navigate(['/login'], { queryParams: { reason: 'expired' } }));
      }
      return throwError(() => err);
    }),
  );
};
