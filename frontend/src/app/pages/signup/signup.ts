import { Component, inject, signal } from '@angular/core';
import {
  AbstractControl,
  NonNullableFormBuilder,
  ReactiveFormsModule,
  ValidationErrors,
  Validators,
} from '@angular/forms';
import { Router, RouterLink } from '@angular/router';
import { signUp } from 'aws-amplify/auth';
import { authErrorMessage } from '../../core/auth';

/** Matches the Cognito pool policy: 10+ chars, upper, lower, number, symbol. */
export function passwordPolicy(control: AbstractControl<string>): ValidationErrors | null {
  const value = control.value ?? '';
  const ok =
    value.length >= 10 &&
    /[A-Z]/.test(value) &&
    /[a-z]/.test(value) &&
    /\d/.test(value) &&
    /[^A-Za-z0-9]/.test(value);
  return ok ? null : { passwordPolicy: true };
}

@Component({
  selector: 'app-signup',
  imports: [ReactiveFormsModule, RouterLink],
  templateUrl: './signup.html',
})
export class Signup {
  private readonly fb = inject(NonNullableFormBuilder);
  private readonly router = inject(Router);

  protected readonly busy = signal(false);
  protected readonly error = signal<string | null>(null);

  protected readonly form = this.fb.group({
    email: ['', [Validators.required, Validators.email]],
    password: ['', [Validators.required, passwordPolicy]],
    confirmPassword: ['', [Validators.required]],
  });

  protected passwordsMismatch(): boolean {
    const { password, confirmPassword } = this.form.getRawValue();
    return confirmPassword.length > 0 && password !== confirmPassword;
  }

  protected async submit(): Promise<void> {
    this.form.markAllAsTouched();
    if (this.form.invalid || this.passwordsMismatch()) {
      return;
    }
    const email = this.form.getRawValue().email.trim();
    const { password } = this.form.getRawValue();
    this.busy.set(true);
    this.error.set(null);
    try {
      const result = await signUp({
        username: email,
        password,
        options: { userAttributes: { email } },
      });
      if (result.nextStep.signUpStep === 'DONE') {
        await this.router.navigate(['/login']);
      } else {
        await this.router.navigate(['/confirm'], { queryParams: { email } });
      }
    } catch (err) {
      this.error.set(authErrorMessage(err));
    } finally {
      this.busy.set(false);
    }
  }
}
