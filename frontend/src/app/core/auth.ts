import { inject } from '@angular/core';
import { CanActivateFn, Router } from '@angular/router';
import { fetchAuthSession } from 'aws-amplify/auth';
import { ConfigService } from './config.service';

/** Returns the current Cognito ACCESS token (never the ID token), or null. */
export async function getAccessToken(): Promise<string | null> {
  try {
    const session = await fetchAuthSession();
    return session.tokens?.accessToken?.toString() ?? null;
  } catch {
    return null;
  }
}

/** Functional guard: only lets signed-in users (with an access token) through. */
export const authGuard: CanActivateFn = async () => {
  const router = inject(Router);
  if (!inject(ConfigService).loaded()) {
    return false;
  }
  const token = await getAccessToken();
  return token ? true : router.createUrlTree(['/login']);
};

/** Pulls a readable message out of an Amplify auth error. */
export function authErrorMessage(err: unknown): string {
  const name = err instanceof Error ? err.name : '';
  switch (name) {
    case 'UsernameExistsException':
      return 'An account with this email already exists.';
    case 'NotAuthorizedException':
      return 'Incorrect email or password.';
    case 'UserNotFoundException':
      return 'Incorrect email or password.';
    case 'CodeMismatchException':
    case 'EnableSoftwareTokenMFAException':
      return 'That code is not correct. Please try again.';
    case 'ExpiredCodeException':
      return 'That code has expired. Please request a new one.';
    case 'LimitExceededException':
    case 'TooManyRequestsException':
      return 'Too many attempts. Please wait a moment and try again.';
    case 'InvalidPasswordException':
      return 'The password does not meet the requirements.';
  }
  if (err instanceof Error && err.message) {
    return err.message;
  }
  return 'Something went wrong. Please try again.';
}
