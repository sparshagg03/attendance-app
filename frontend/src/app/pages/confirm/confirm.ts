import { Component, OnInit, inject, signal } from '@angular/core';
import { NonNullableFormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { confirmSignUp, resendSignUpCode } from 'aws-amplify/auth';
import { authErrorMessage } from '../../core/auth';

@Component({
  selector: 'app-confirm',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './confirm.html',
})
export class Confirm implements OnInit {
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly router = inject(Router);
  private readonly route = inject(ActivatedRoute);

  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);
  protected readonly info = signal<string | null>(null);

  protected readonly form = this.fb.group({
    email: ['', [Validators.required, Validators.email]],
    code: ['', [Validators.required, Validators.pattern(/^\s*\d{6}\s*$/)]],
  });

  ngOnInit(): void {
    const email = this.route.snapshot.queryParamMap.get('email');
    if (email) {
      this.form.controls.email.setValue(email);
      this.info.set(`We sent a verification code to ${email}.`);
    }
  }

  protected async submit(): Promise<void> {
    this.form.markAllAsTouched();
    if (this.form.invalid) {
      return;
    }
    const email = this.form.getRawValue().email.trim();
    const code = this.form.getRawValue().code.trim();
    this.busy.set(true);
    this.error.set(null);
    try {
      await confirmSignUp({ username: email, confirmationCode: code });
      await this.router.navigate(['/login'], { queryParams: { confirmed: '1' } });
    } catch (err) {
      this.error.set(authErrorMessage(err));
    } finally {
      this.busy.set(false);
    }
  }

  protected async resend(): Promise<void> {
    const emailControl = this.form.controls.email;
    emailControl.markAsTouched();
    if (emailControl.invalid) {
      return;
    }
    const email = emailControl.value.trim();
    this.busy.set(true);
    this.error.set(null);
    this.info.set(null);
    try {
      await resendSignUpCode({ username: email });
      this.info.set(`A new code was sent to ${email}.`);
    } catch (err) {
      this.error.set(authErrorMessage(err));
    } finally {
      this.busy.set(false);
    }
  }
}
