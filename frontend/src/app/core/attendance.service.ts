import { HttpClient } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import { Observable, map } from 'rxjs';
import { ConfigService } from './config.service';

export interface AttendanceRecord {
  /** YYYY-MM-DD (IST) */
  date: string;
  /** ISO-8601 with +05:30 offset */
  markedAt: string;
}

@Injectable({ providedIn: 'root' })
export class AttendanceService {
  private readonly http = inject(HttpClient);
  private readonly config = inject(ConfigService);

  mark(): Observable<AttendanceRecord> {
    return this.http.post<AttendanceRecord>(this.config.api('/attendance'), {});
  }

  myHistory(): Observable<AttendanceRecord[]> {
    return this.http
      .get<{ items?: AttendanceRecord[] }>(this.config.api('/attendance/me'))
      .pipe(map((body) => body.items ?? []));
  }
}

/** Today's date in IST (fixed +05:30) as YYYY-MM-DD. */
export function todayIst(now: number = Date.now()): string {
  const IST_OFFSET_MS = (5 * 60 + 30) * 60 * 1000;
  return new Date(now + IST_OFFSET_MS).toISOString().slice(0, 10);
}

/** HH:MM taken from the server's ISO timestamp (already in IST). */
export function timeOf(markedAt: string): string {
  const match = /T(\d{2}):(\d{2})/.exec(markedAt);
  return match ? `${match[1]}:${match[2]}` : markedAt;
}
