import { Injectable, computed, signal } from '@angular/core';
import { Amplify } from 'aws-amplify';

export interface AppConfig {
  userPoolId: string;
  userPoolClientId: string;
  /** API base URL, always stored without a trailing slash. */
  apiUrl: string;
}

const REQUIRED_KEYS = ['userPoolId', 'userPoolClientId', 'apiUrl'] as const;

function parseConfig(raw: unknown): AppConfig {
  if (typeof raw !== 'object' || raw === null) {
    throw new Error('config.json is not a JSON object.');
  }
  const record = raw as Record<string, unknown>;
  for (const key of REQUIRED_KEYS) {
    const value = record[key];
    if (typeof value !== 'string' || value.trim() === '') {
      throw new Error(`config.json is missing a value for "${key}".`);
    }
  }
  return {
    userPoolId: (record['userPoolId'] as string).trim(),
    userPoolClientId: (record['userPoolClientId'] as string).trim(),
    apiUrl: (record['apiUrl'] as string).trim().replace(/\/+$/, ''),
  };
}

/**
 * Loads the runtime configuration from /config.json before the app bootstraps
 * and configures Amplify Auth with it. Nothing here is hardcoded.
 */
@Injectable({ providedIn: 'root' })
export class ConfigService {
  private readonly current = signal<AppConfig | null>(null);

  /** Set when /config.json could not be loaded; the app shows an error screen. */
  readonly error = signal<string | null>(null);
  readonly loaded = computed(() => this.current() !== null);

  get config(): AppConfig {
    const cfg = this.current();
    if (!cfg) {
      throw new Error('Runtime configuration has not been loaded.');
    }
    return cfg;
  }

  /** Joins an API path onto apiUrl, e.g. api('/attendance/me'). */
  api(path: string): string {
    return `${this.config.apiUrl}/${path.replace(/^\/+/, '')}`;
  }

  /** True if the URL targets our API (exact base or a path under it). */
  isApiUrl(url: string): boolean {
    const cfg = this.current();
    if (!cfg) {
      return false;
    }
    return (
      url === cfg.apiUrl || url.startsWith(`${cfg.apiUrl}/`) || url.startsWith(`${cfg.apiUrl}?`)
    );
  }

  async load(): Promise<void> {
    try {
      const response = await fetch('/config.json', { cache: 'no-store' });
      if (!response.ok) {
        throw new Error(`/config.json returned HTTP ${response.status}.`);
      }
      let raw: unknown;
      try {
        raw = await response.json();
      } catch {
        throw new Error('/config.json is missing or is not valid JSON.');
      }
      const cfg = parseConfig(raw);
      Amplify.configure({
        Auth: {
          Cognito: {
            userPoolId: cfg.userPoolId,
            userPoolClientId: cfg.userPoolClientId,
          },
        },
      });
      this.current.set(cfg);
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      console.error('Failed to load runtime configuration:', message);
      this.error.set(message);
    }
  }
}
