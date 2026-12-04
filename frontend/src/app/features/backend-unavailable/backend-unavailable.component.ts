import { ChangeDetectionStrategy, Component, DestroyRef, inject, signal } from '@angular/core';
import { TranslatePipe } from '@ngx-translate/core';
import { BackendStatusService } from '../../core/services/backend-status.service';

export const RETRY_DELAY_S = 5;

/** Shown when the backend does not answer at startup; retries until it comes back. */
@Component({
  selector: 'app-backend-unavailable',
  imports: [TranslatePipe],
  templateUrl: './backend-unavailable.component.html',
  styleUrl: './backend-unavailable.component.css',
  changeDetection: ChangeDetectionStrategy.OnPush,
  host: { class: 'd-block' },
})
export class BackendUnavailableComponent {
  private readonly backend = inject(BackendStatusService);

  readonly countdown = signal(RETRY_DELAY_S);
  readonly retrying = signal(false);

  constructor() {
    const timer = setInterval(() => this.tick(), 1000);
    inject(DestroyRef).onDestroy(() => clearInterval(timer));
  }

  private tick(): void {
    if (this.retrying()) return;
    const next = this.countdown() - 1;
    if (next > 0) {
      this.countdown.set(next);
      return;
    }
    void this.retry();
  }

  /** Probe the backend now; reload the application once it answers. */
  async retry(): Promise<void> {
    this.retrying.set(true);
    try {
      if (await this.backend.probe()) {
        // Start afresh: session, routes and translations load as on a normal start.
        window.location.reload();
        return;
      }
    } finally {
      this.retrying.set(false);
      this.countdown.set(RETRY_DELAY_S);
    }
  }
}
