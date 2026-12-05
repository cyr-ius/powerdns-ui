import { HttpClient } from '@angular/common/http';
import { Component, inject, signal } from '@angular/core';
import { form, FormField, required, submit, validate } from '@angular/forms/signals';
import { TranslatePipe } from '@ngx-translate/core';
import { firstValueFrom } from 'rxjs';
import { AuthService } from '../../../core/services/auth.service';
import { ServerService } from '../../../core/services/server.service';
import { PasswordPolicyComponent } from '../../../shared/components/password-policy/password-policy.component';
import { passwordMeetsPolicy } from '../../../shared/utils/password-policy';

/** Password tab: change one's own password, the current one required. */
@Component({
  selector: 'app-profile-password',
  imports: [FormField, TranslatePipe, PasswordPolicyComponent],
  templateUrl: './profile-password.component.html',
  styleUrl: './profile-password.component.css',
})
export class ProfilePasswordComponent {
  readonly auth = inject(AuthService);
  private readonly http = inject(HttpClient);
  private readonly server = inject(ServerService);

  readonly isChangingPassword = signal(false);
  readonly passwordSuccess = signal(false);
  readonly passwordError = signal<string | null>(null);

  readonly passwordModel = signal({
    current_password: '',
    new_password: '',
    confirm_password: '',
  });
  readonly passwordForm = form(this.passwordModel, s => {
    required(s.current_password, { message: 'PROFILE.CURRENT_PASSWORD_REQUIRED' });
    required(s.new_password, { message: 'PROFILE.NEW_PASSWORD_REQUIRED' });
    required(s.confirm_password, { message: 'PROFILE.CONFIRM_PASSWORD_REQUIRED' });
    validate(s.new_password, ({ value }) =>
      passwordMeetsPolicy(value())
        ? null
        : { kind: 'passwordPolicy', message: 'PASSWORD_POLICY.NOT_MET' }
    );
  });

  onChangePassword(): void {
    submit(this.passwordForm, async () => {
      const { current_password, new_password, confirm_password } = this.passwordModel();
      if (new_password !== confirm_password) {
        this.passwordError.set('PASSWORD_POLICY.MISMATCH');
        return;
      }
      this.isChangingPassword.set(true);
      this.passwordError.set(null);
      this.passwordSuccess.set(false);
      try {
        await firstValueFrom(
          this.http.put('/api/auth/change-password', { current_password, new_password })
        );
        this.passwordSuccess.set(true);
        this.passwordModel.set({ current_password: '', new_password: '', confirm_password: '' });
        if (this.auth.mustChangePassword()) {
          // Lifts the restriction: the guard and the API let the user through again.
          await this.auth.fetchCurrentUser();
          if (this.auth.isAdmin()) {
            void this.server.init();
          }
        }
      } catch (err: unknown) {
        const detail = (err as { error?: { detail?: string } })?.error?.detail;
        this.passwordError.set(detail ?? 'PROFILE.CHANGE_PASSWORD_ERROR');
      } finally {
        this.isChangingPassword.set(false);
      }
    });
  }
}
