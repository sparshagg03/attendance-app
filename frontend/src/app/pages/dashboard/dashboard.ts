import { HttpErrorResponse } from '@angular/common/http';
import { Component, OnInit, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { fetchUserAttributes, getCurrentUser, signOut } from 'aws-amplify/auth';
import { firstValueFrom } from 'rxjs';
import {
  AttendanceRecord,
  AttendanceService,
  timeOf,
  todayIst,
} from '../../core/attendance.service';

type Notice = { kind: 'success' | 'error' | 'info'; text: string };

@Component({
  selector: 'app-dashboard',
  templateUrl: './dashboard.html',
  styleUrl: './dashboard.scss',
})
export class Dashboard implements OnInit {
  private readonly attendance = inject(AttendanceService);
  private readonly router = inject(Router);

  protected readonly email = signal<string>('');
  protected readonly history = signal<AttendanceRecord[]>([]);
  protected readonly loadingHistory = signal(false);
  protected readonly historyError = signal<string | null>(null);
  protected readonly marking = signal(false);
  protected readonly notice = signal<Notice | null>(null);
  /** Set when the server answers 409, even if history has not caught up. */
  private readonly alreadyMarked = signal(false);

  protected readonly markedToday = computed(
    () => this.alreadyMarked() || this.history().some((r) => r.date === todayIst()),
  );

  protected readonly timeOf = timeOf;

  async ngOnInit(): Promise<void> {
    void this.loadEmail();
    await this.loadHistory();
  }

  protected async markAttendance(): Promise<void> {
    if (this.marking() || this.markedToday()) {
      return;
    }
    this.marking.set(true);
    this.notice.set(null);
    try {
      const record = await firstValueFrom(this.attendance.mark());
      this.notice.set({ kind: 'success', text: `Attendance marked at ${timeOf(record.markedAt)}` });
      await this.loadHistory();
    } catch (err) {
      if (err instanceof HttpErrorResponse && err.status === 409) {
        this.alreadyMarked.set(true);
        this.notice.set({ kind: 'info', text: 'Already marked today' });
      } else {
        await this.handleError(err, (text) => this.notice.set({ kind: 'error', text }));
      }
    } finally {
      this.marking.set(false);
    }
  }

  protected async logout(): Promise<void> {
    try {
      await signOut();
    } finally {
      await this.router.navigate(['/login']);
    }
  }

  private async loadHistory(): Promise<void> {
    this.loadingHistory.set(true);
    this.historyError.set(null);
    try {
      this.history.set(await firstValueFrom(this.attendance.myHistory()));
    } catch (err) {
      await this.handleError(err, (text) => this.historyError.set(text));
    } finally {
      this.loadingHistory.set(false);
    }
  }

  private async loadEmail(): Promise<void> {
    try {
      const user = await getCurrentUser();
      const loginId = user.signInDetails?.loginId;
      if (loginId) {
        this.email.set(loginId);
        return;
      }
      const attrs = await fetchUserAttributes();
      this.email.set(attrs.email ?? user.username);
    } catch {
      // Display only; the API calls carry identity via the access token.
    }
  }

  private async handleError(err: unknown, show: (text: string) => void): Promise<void> {
    if (!(err instanceof HttpErrorResponse)) {
      show('Something went wrong. Please try again.');
      return;
    }
    switch (err.status) {
      case 401:
        show('Your session has expired. Please sign in again.');
        try {
          await signOut();
        } finally {
          await this.router.navigate(['/login'], { queryParams: { reason: 'expired' } });
        }
        return;
      case 403:
        show('You are not allowed to do that.');
        return;
      case 0:
        show('Could not reach the server. Check your connection and try again.');
        return;
      default: {
        const body: unknown = err.error;
        const message =
          typeof body === 'object' && body !== null && 'message' in body
            ? String((body as { message: unknown }).message)
            : null;
        show(message || `Request failed (HTTP ${err.status}). Please try again.`);
      }
    }
  }
}
