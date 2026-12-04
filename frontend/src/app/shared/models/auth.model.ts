export interface User {
  id: number;
  username: string;
  email: string | null;
  is_active: boolean;
  is_oidc: boolean;
  is_admin: boolean;
  is_account_admin: boolean;
  /** Set until the user replaces a password given to them (initial admin, CLI reset). */
  must_change_password: boolean;
  /** Interface theme, remembered per user on the server. */
  theme: 'auto' | 'light' | 'dark';
}

export interface OidcConfig {
  enabled: boolean;
  client_id: string | null;
  local_login_disabled: boolean;
}

export interface LogoutResponse {
  /** Provider end_session URL when RP-initiated logout applies. */
  logout_url: string | null;
}
