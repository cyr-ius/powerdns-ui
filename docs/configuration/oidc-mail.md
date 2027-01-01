# OIDC & Mail Connectors

## OIDC single sign-on

SSO configuration (Keycloak, Authentik, and any OpenID Connect–compliant provider) is done entirely from the web interface: **Administration → OIDC**. No environment variables are required — settings are stored in the database, and can optionally be overridden/pinned via the [environment variables](environment-variables.md#oidc-mail-connectors) documented above.

Configurable fields: enable/disable, Client ID, Client Secret, Discovery URL, Redirect URI, scopes, disable local login, RP-initiated logout. See the full list of overridable variables in [Environment Variables](environment-variables.md#oidc-mail-connectors).

Both secrets are encrypted in the database, with a key derived from `SECRET_KEY`:

- This protects a copy of the database alone. With SQLite and a generated key, the database and the key are both in `DATA_DIR`: set `SECRET_KEY` in the environment to keep them apart.
- **Changing `SECRET_KEY` makes them unreadable**: the connectors stop until you type the secrets again. If local sign-in is disabled, nobody can sign in any more: set `OIDC_CLIENT_SECRET`, or `OIDC_ONLY=false`, in the environment and restart.
- Going back to an older version also requires typing them again. Backups made before the encryption still hold them in clear: renew the secrets after the upgrade.
- When the generated key cannot be written to `DATA_DIR`, the secrets stay in clear, as they would be lost at the next restart.

The Client Secret and the SMTP password are write-only: once saved, they are never sent back to the browser. Leave the field empty to keep the stored value, or type a new one to replace it. The stored value is kept only for the same destination: changing the Client ID or the Discovery URL (OIDC), or the host, port or user name (SMTP), requires typing the secret again, so that it is never sent to another server.

### Safety guarantees

- **`OIDC_ONLY`** (former `OIDC_LOCAL_LOGIN_DISABLED`) is only honoured while at least one **active OIDC administrator** exists — the application refuses any change that would lock everyone out of the interface.
- An OIDC identity can **never take over an existing local account** — accounts are matched explicitly, not silently merged by e-mail or username.
- The `issuer` of the discovery document must be the **configured issuer** (the Discovery URL without `/.well-known/openid-configuration`), a final slash aside. Otherwise the SSO login is refused and the server log names the issuer advertised. Use the public address of the provider, not an internal one (`http://keycloak:8080/…`).
- **`OIDC_LOGOUT_ENABLED`** requires the provider to advertise an `end_session_endpoint` in its discovery document. The `id_token` received at sign-in is kept in an HttpOnly cookie and replayed as `id_token_hint` on logout. `OIDC_POST_LOGOUT_REDIRECT_URI` must be registered with the provider as an allowed post-logout redirect URI.

## Mail (SMTP) connector

Configured from **Administration → Mail**, used to send audit alert notifications by e-mail (login failures, deletions, etc. — filterable via `SMTP_ALERT_*`).

The Mail settings screen offers a **Send a test e-mail** button that probes the relay with the settings as currently displayed on screen, without saving them first — useful to validate credentials and TLS mode before committing a configuration change.

Choose exactly one of:

- `SMTP_SECURITY=tls` (or `SMTP_USE_TLS=true`) for implicit TLS (SMTPS, typically port 465).
- `SMTP_SECURITY=starttls` (or `SMTP_USE_STARTTLS=true`) for a STARTTLS upgrade over a plaintext connection (typically port 587, the default).
- `SMTP_SECURITY=none` for a plaintext relay.

With `tls` and `starttls`, the certificate of the relay must be valid for `SMTP_HOST`: a self-signed or expired certificate is refused. For a relay whose certificate comes from a private authority, mount a PEM file holding that authority **and** the public ones, and set the `SSL_CERT_FILE` variable of the container to its path: it replaces the default authorities for every outgoing TLS connection.
