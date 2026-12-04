import { Injectable, computed, inject, signal } from '@angular/core';
import { PersonalAccessToken, TokensService } from '../../../core/services/tokens.service';

/**
 * Personal access tokens of the current user, shared by the profile page (the count
 * in its tab) and the tokens tab. Provided by the profile page.
 */
@Injectable()
export class ProfileTokensStore {
  private readonly tokensSvc = inject(TokensService);

  readonly keys = signal<PersonalAccessToken[]>([]);
  readonly isLoading = signal(false);
  readonly error = signal<string | null>(null);
  /** Number of expired tokens among the current user's tokens. */
  readonly expiredCount = computed(() => this.keys().filter(k => k.is_expired).length);

  async load(): Promise<void> {
    this.isLoading.set(true);
    this.error.set(null);
    try {
      this.keys.set(await this.tokensSvc.listTokens());
    } catch {
      this.error.set('TOKENS.LOAD_ERROR');
    } finally {
      this.isLoading.set(false);
    }
  }
}
