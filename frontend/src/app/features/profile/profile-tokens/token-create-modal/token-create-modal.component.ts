import { Component, inject, output, signal } from '@angular/core';
import { form, FormField, required, submit } from '@angular/forms/signals';
import { TranslatePipe } from '@ngx-translate/core';
import {
  PersonalAccessTokenCreated,
  TokensService,
} from '../../../../core/services/tokens.service';
import { ModalDirective } from '../../../../shared/directives/modal.directive';

/** Modal that creates a personal access token. */
@Component({
  selector: 'app-token-create-modal',
  imports: [ModalDirective, FormField, TranslatePipe],
  templateUrl: './token-create-modal.component.html',
  styleUrl: './token-create-modal.component.css',
})
export class TokenCreateModalComponent {
  private readonly tokensSvc = inject(TokensService);

  readonly created = output<PersonalAccessTokenCreated>();
  readonly closed = output<void>();

  readonly isCreating = signal(false);
  readonly createError = signal<string | null>(null);

  /** Durations offered at creation (days); "" = unlimited. */
  readonly durationOptions: { value: string; label: string }[] = [
    { value: '7', label: 'TOKENS.DURATION_7D' },
    { value: '30', label: 'TOKENS.DURATION_30D' },
    { value: '90', label: 'TOKENS.DURATION_90D' },
    { value: '180', label: 'TOKENS.DURATION_180D' },
    { value: '365', label: 'TOKENS.DURATION_365D' },
    { value: '', label: 'TOKENS.DURATION_UNLIMITED' },
  ];

  readonly createModel = signal({ name: '', secret: '', comment: '', duration: '90' });
  readonly createForm = form(this.createModel, s => {
    required(s.name, { message: 'TOKENS.NAME_REQUIRED' });
  });

  onCreate(): void {
    submit(this.createForm, async () => {
      this.isCreating.set(true);
      this.createError.set(null);
      try {
        const { name, secret, comment, duration } = this.createModel();
        this.created.emit(
          await this.tokensSvc.createToken(
            name,
            secret.trim() || undefined,
            comment.trim() || undefined,
            duration ? Number(duration) : null
          )
        );
      } catch {
        this.createError.set('TOKENS.CREATE_ERROR');
      } finally {
        this.isCreating.set(false);
      }
    });
  }
}
