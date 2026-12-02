import { NgTemplateOutlet } from '@angular/common';
import { Component, OnInit, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { SignInOutput, confirmSignIn, signIn } from 'aws-amplify/auth';
import { toDataURL } from 'qrcode';
import { authErrorMessage, getAccessToken } from '../../core/auth';

type Stage = 'credentials' | 'totpSetup' | 'totpCode';

const TOTP_ISSUER = 'AttendanceApp';

@Component({
  selector: 'app-login',
  imports: [ReactiveFormsModule, RouterLink, NgTemplateOutlet],
  templateUrl: './login.html',
  styleUrl: './login.scss',
})
export class Login implements OnInit {
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);

  protected readonly stage = signal<Stage>('credentials');
  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly info = signal<string | null>(null);
  protected readonly qrDataUrl = signal<string | null>(null);
  protected readonly secretKey = signal<string | null>(null);

  protected readonly credentials = this.fb.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required]],
  });

  protected readonly totp = this.fb.group({
    code: ['', [Validators.required, Validators.pattern(/^\s*\d{6}\s*$/)]],
  });

  private email = '';

  async ngOnInit(): Promise<void> {
    const params = this.route.snapshot.queryParamMap;
    if (params.get('reason') === 'expired') {
      this.error.set('Your session has expired. Please sign in again.');
    } else if (params.get('confirmed') === '1') {
      this.info.set('Your account is confirmed. Please sign in.');
    }

    if (await getAccessToken()) {
      await this.router.navigate(['/dashboard']);
    }
  }

  protected async submitCredentials(): Promise<void> {
    this.credentials.markAllAsTouched();
    if (this.credentials.invalid) {
      return;
    }
    this.email = this.credentials.getRawValue().email.trim();
    const { password } = this.credentials.getRawValue();
    await this.run(async () => {
      const result = await signIn({ username: this.email, password });
      await this.handleNextStep(result);
    });
  }

  protected async submitTotp(): Promise<void> {
    this.totp.markAllAsTouched();
    if (this.totp.invalid) {
      return;
    }
    const code = this.totp.getRawValue().code.trim();
    await this.run(async () => {
      const result = await confirmSignIn({ challengeResponse: code });
      await this.handleNextStep(result);
    });
  }

  protected startOver(): void {
    this.stage.set('credentials');
    this.totp.reset();
    this.qrDataUrl.set(null);
    this.secretKey.set(null);
    this.error.set(null);
    this.info.set(null);
  }

  private async handleNextStep(result: SignInOutput): Promise<void> {
    const { nextStep } = result;
    if (nextStep.signInStep !== 'CONTINUE_SIGN_IN_WITH_TOTP_SETUP') {
      // Don't keep the TOTP secret in memory once setup is past.
      this.secretKey.set(null);
      this.qrDataUrl.set(null);
    }
    switch (nextStep.signInStep) {
      case 'CONTINUE_SIGN_IN_WITH_TOTP_SETUP': {
        const details = nextStep.totpSetupDetails;
        const uri = details.getSetupUri(TOTP_ISSUER, this.email);
        this.secretKey.set(details.sharedSecret);
        this.qrDataUrl.set(await toDataURL(uri.toString(), { width: 220, margin: 1 }));
        this.totp.reset();
        this.stage.set('totpSetup');
        return;
      }
      case 'CONFIRM_SIGN_IN_WITH_TOTP_CODE':
        this.totp.reset();
        this.stage.set('totpCode');
        return;
      case 'CONFIRM_SIGN_UP':
        await this.router.navigate(['/confirm'], { queryParams: { email: this.email } });
        return;
      case 'DONE':
        await this.router.navigate(['/dashboard']);
        return;
      default:
        this.error.set(
          `This sign-in step is not supported by the app (${nextStep.signInStep}). Please contact support.`,
        );
    }
  }

  private async run(action: () => Promise<void>): Promise<void> {
    this.busy.set(true);
    this.error.set(null);
    this.info.set(null);
    try {
      await action();
    } catch (err) {
      if (err instanceof Error && err.name === 'UserAlreadyAuthenticatedException') {
        await this.router.navigate(['/dashboard']);
        return;
      }
      this.error.set(authErrorMessage(err));
    } finally {
      this.busy.set(false);
    }
  }
}
