import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { App } from './app';
import { timeOf, todayIst } from './core/attendance.service';
import { ConfigService } from './core/config.service';
import { passwordPolicy } from './pages/signup/signup';
import { FormControl } from '@angular/forms';

describe('App', () => {
  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
      providers: [provideRouter([])],
    }).compileComponents();
  });

  it('should create the app', () => {
    const fixture = TestBed.createComponent(App);
    expect(fixture.componentInstance).toBeTruthy();
  });

  it('shows the configuration error screen when config.json failed to load', async () => {
    TestBed.inject(ConfigService).error.set('/config.json returned HTTP 404.');
    const fixture = TestBed.createComponent(App);
    await fixture.whenStable();
    const el = fixture.nativeElement as HTMLElement;
    expect(el.querySelector('h1')?.textContent).toContain('App configuration missing');
    expect(el.textContent).toContain('HTTP 404');
  });
});

describe('helpers', () => {
  it('todayIst rolls over at IST midnight', () => {
    // 2026-12-01T18:29:59Z is 23:59:59 IST, 18:30Z is 00:00 IST next day.
    expect(todayIst(Date.UTC(2026, 11, 1, 18, 29, 59))).toBe('2026-12-01');
    expect(todayIst(Date.UTC(2026, 11, 1, 18, 30, 0))).toBe('2026-12-02');
  });

  it('timeOf extracts HH:MM from the server timestamp', () => {
    expect(timeOf('2026-12-02T09:05:41+05:30')).toBe('09:05');
  });

  it('passwordPolicy enforces the Cognito rules', () => {
    expect(passwordPolicy(new FormControl('Short1!', { nonNullable: true }))).not.toBeNull();
    expect(passwordPolicy(new FormControl('alllowercase1!', { nonNullable: true }))).not.toBeNull();
    expect(passwordPolicy(new FormControl('NoSymbolHere1', { nonNullable: true }))).not.toBeNull();
    expect(passwordPolicy(new FormControl('GoodPassw0rd!', { nonNullable: true }))).toBeNull();
  });
});
