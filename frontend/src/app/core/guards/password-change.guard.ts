import { inject } from '@angular/core';
import { CanActivateChildFn, Router } from '@angular/router';
import { AuthService } from '../services/auth.service';

/**
 * Keeps a user who must change their password on the profile page.
 * Only hides the navigation: the API refuses the other calls itself.
 */
export const passwordChangeGuard: CanActivateChildFn = (_route, state) => {
  const auth = inject(AuthService);
  if (!auth.mustChangePassword() || state.url.split('?')[0] === '/profile') {
    return true;
  }
  return inject(Router).createUrlTree(['/profile']);
};
