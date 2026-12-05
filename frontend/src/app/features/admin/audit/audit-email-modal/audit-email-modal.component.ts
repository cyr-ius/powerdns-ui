import { Component, inject, input, linkedSignal, output, signal } from '@angular/core';
import { disabled, form, FormField, required, submit } from '@angular/forms/signals';
import { TranslatePipe } from '@ngx-translate/core';
import { AuditService } from '../../../../core/services/audit.service';
import { ModalDirective } from '../../../../shared/directives/modal.directive';
import { SmtpSettings } from '../../../../shared/models/audit.model';
import { actionLabel, resourceLabel } from '../audit-labels';

/** Modal that chooses which audit events are sent by e-mail. */
@Component({
  selector: 'app-audit-email-modal',
  imports: [ModalDirective, FormField, TranslatePipe],
  templateUrl: './audit-email-modal.component.html',
  styleUrl: './audit-email-modal.component.css',
})
export class AuditEmailModalComponent {
  private readonly auditService = inject(AuditService);

  readonly settings = input.required<SmtpSettings>();
  readonly saved = output<SmtpSettings>();
  readonly closed = output<void>();

  readonly emailError = signal<string | null>(null);
  readonly emailModel = linkedSignal<SmtpSettings>(() => ({ ...this.settings() }));
  readonly emailForm = form(this.emailModel, p => {
    required(p.recipient_email, { message: 'AUDIT.EMAIL_RECIPIENT_REQUIRED' });
    disabled(p.recipient_email, ({ valueOf }) => valueOf(p.enabled) !== true);
  });

  readonly actionLabel = actionLabel;
  readonly resourceLabel = resourceLabel;
  readonly alertActions = [
    'login',
    'change_password',
    'reset_password',
    'create',
    'update',
    'delete',
    'update_records',
    'update_oidc_settings',
  ];
  readonly alertResources = ['auth', 'user', 'account', 'zone', 'oidc_settings'];
  readonly alertStatuses = ['success', 'failure'];

  isChecked(list: string[], value: string): boolean {
    return list.includes(value);
  }

  toggleFilter(field: 'alert_actions' | 'alert_resources' | 'alert_statuses', value: string): void {
    const current = [...this.emailModel()[field]];
    const idx = current.indexOf(value);
    if (idx === -1) {
      current.push(value);
    } else {
      current.splice(idx, 1);
    }
    this.emailModel.update(m => ({ ...m, [field]: current }));
  }

  async saveEmail(): Promise<void> {
    submit(this.emailForm, async () => {
      this.emailError.set(null);
      try {
        this.saved.emit(await this.auditService.updateSmtpSettings(this.emailModel()));
      } catch {
        this.emailError.set('Error occurred while saving.');
      }
    });
  }
}
