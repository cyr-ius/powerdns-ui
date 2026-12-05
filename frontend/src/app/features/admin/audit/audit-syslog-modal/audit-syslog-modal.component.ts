import { Component, inject, input, linkedSignal, output, signal } from '@angular/core';
import { disabled, form, FormField, required, submit } from '@angular/forms/signals';
import { TranslatePipe } from '@ngx-translate/core';
import { AuditService } from '../../../../core/services/audit.service';
import { ModalDirective } from '../../../../shared/directives/modal.directive';
import { SyslogSettings } from '../../../../shared/models/audit.model';

/** Modal that configures the forwarding of the audit events to syslog. */
@Component({
  selector: 'app-audit-syslog-modal',
  imports: [ModalDirective, FormField, TranslatePipe],
  templateUrl: './audit-syslog-modal.component.html',
  styleUrl: './audit-syslog-modal.component.css',
})
export class AuditSyslogModalComponent {
  private readonly auditService = inject(AuditService);

  readonly settings = input.required<SyslogSettings>();
  readonly saved = output<SyslogSettings>();
  readonly closed = output<void>();

  readonly syslogError = signal<string | null>(null);
  readonly syslogModel = linkedSignal<SyslogSettings>(() => ({ ...this.settings() }));
  readonly syslogForm = form(this.syslogModel, p => {
    required(p.host, { message: 'AUDIT.SYSLOG_HOST_REQUIRED' });
    required(p.port, { message: 'AUDIT.SYSLOG_PORT_REQUIRED' });
    disabled(p.host, ({ valueOf }) => valueOf(p.enabled) !== true);
    disabled(p.port, ({ valueOf }) => valueOf(p.enabled) !== true);
    disabled(p.protocol, ({ valueOf }) => valueOf(p.enabled) !== true);
    disabled(p.facility, ({ valueOf }) => valueOf(p.enabled) !== true);
    disabled(p.app_name, ({ valueOf }) => valueOf(p.enabled) !== true);
  });

  readonly facilities = [
    'kern',
    'user',
    'mail',
    'daemon',
    'auth',
    'syslog',
    'local0',
    'local1',
    'local2',
    'local3',
    'local4',
    'local5',
    'local6',
    'local7',
  ];

  async saveSyslog(): Promise<void> {
    submit(this.syslogForm, async () => {
      this.syslogError.set(null);
      try {
        this.saved.emit(await this.auditService.updateSyslogSettings(this.syslogModel()));
      } catch {
        this.syslogError.set('Error occurred while saving.');
      }
    });
  }
}
