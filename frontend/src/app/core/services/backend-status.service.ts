import { HttpClient } from '@angular/common/http';
import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

/** Whether the backend answers its health probe; checked before anything else loads. */
@Injectable({ providedIn: 'root' })
export class BackendStatusService {
  private readonly http = inject(HttpClient);
  private readonly _available = signal(true);

  readonly available = this._available.asReadonly();

  /** Probe /api/health and remember the answer. */
  async probe(): Promise<boolean> {
    try {
      await firstValueFrom(this.http.get('/api/health'));
      this._available.set(true);
    } catch {
      this._available.set(false);
    }
    return this._available();
  }
}
