# Environment Variables

Every variable can also be set in a `.env` file in the working directory: [`.env.example`](https://github.com/cyr-ius/powerdns-ui/blob/master/.env.example) lists them all with their defaults.

## Core

| Variable                          | Default                             | Description                                                                                                                |
| --------------------------------- | ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `ADMIN_USERNAME`                  | `admin`                             | Super-administrator account name created at startup                                                                        |
| `SECRET_KEY`                      | _(empty)_                           | JWT signing key, also used to encrypt the [OIDC and SMTP secrets](oidc-mail.md), of 32 bytes at least (the application refuses to start with a shorter one) — when unset, a random key is generated and persisted under `DATA_DIR`                                     |
| `SECRET_KEY_FILE`                 | `DATA_DIR/.secret_key`              | File that keeps the generated signing key, when `SECRET_KEY` is unset                                                      |
| `TOKEN_EXPIRE_MINUTES`            | `480`                               | Token validity duration (minutes); former name `ACCESS_TOKEN_EXPIRE_MINUTES`, still read                                   |
| `PDNS_AUTH_API_URL`               | `http://pdns:8081`                  | PowerDNS REST API URL                                                                                                      |
| `PDNS_AUTH_API_KEY`               | **required**                        | PowerDNS API key (`api-key` in pdns.conf); the application refuses to start without it                                     |
| `DATABASE_URL`                    | `sqlite+aiosqlite:///…/database.db` | Database URL of the UI: SQLite (`sqlite+aiosqlite://`) or MySQL/MariaDB (`mysql+aiomysql://`); the schema is migrated at startup |
| `DATABASE_ECHO`                   | `false`                             | Log every SQL statement, without its values (debugging only)                                                               |
| `DATA_DIR`                        | `/var/lib/powerdns-ui`              | Data directory (SQLite)                                                                                                    |
| `LOG_LEVEL`                       | `INFO`                              | Log level (`DEBUG`, `INFO`, `WARNING`, `ERROR`)                                                                            |
| `SWAGGER_ENABLED`                 | `false`                             | Expose the Swagger UI (`/api/docs`) and OpenAPI schema                                                                     |
| `API_KEYS_ENABLED`                | `true`                              | Allow personal access tokens; when `false` the API refuses them and the UI hides their management                          |
| `UPDATE_CHECK_ENABLED`            | `true`                              | Ask GitHub for the latest release (About page); the backend makes the call, through `HTTPS_PROXY`                         |
| `AUDIT_RETENTION_DAYS`            | `0`                                 | Delete the audit entries older than this number of days; `0` keeps them all                                                |
| `AUDIT_MAX_EVENTS`                | `0`                                 | Keep only the newest entries of the audit log; `0` keeps them all                                                          |
| `WEB_CONCURRENCY`                 | `1`                                 | Number of Uvicorn worker processes; raise it for more load (the state is shared through the database) |
| `APP_VERSION`                     | `1.0.0`                             | Application version (injected via `--build-arg VERSION=x.y.z`)                                                             |
| `TRUSTED_PROXIES`                 | _(empty)_                           | Comma-separated proxy IPs/CIDRs whose `X-Forwarded-For` and `X-Forwarded-Proto` are trusted (needed for the `Secure` cookie behind a TLS proxy) — see [Rate Limiting & Reverse Proxy](rate-limiting.md) |
| `RATE_LIMIT_ENABLED`              | `true`                              | Enable the per-IP rate limiter on `/api/*` routes (counters shared through the database)                                                                |
| `RATE_LIMIT_MAX_REQUESTS`         | `300`                               | Max requests per IP within the global window                                                                               |
| `RATE_LIMIT_WINDOW_SECONDS`       | `60`                                | Global sliding-window duration (seconds)                                                                                   |
| `RATE_LIMIT_AUTH_MAX_REQUESTS`    | `10`                                | Max login attempts per IP within the login window; former name `RATE_LIMIT_LOGIN_MAX_ATTEMPTS`, still read                 |
| `RATE_LIMIT_LOGIN_ACCOUNT_MAX_ATTEMPTS` | `50`                          | Max login attempts per account within the login window, from all addresses together                                         |
| `RATE_LIMIT_LOGIN_WINDOW_SECONDS` | `300`                               | Login sliding-window duration (seconds)                                                                                    |
| `RATE_LIMIT_LOGIN_PATH`           | `/api/auth/login`                   | Path the stricter login budget applies to                                                                                  |

## OIDC & Mail connectors

Both connectors can be configured entirely from the settings screens and are stored in the database — no environment variable is strictly required. Any variable below **overrides** the stored value and is shown read-only in the interface, so all or part of the configuration can be pinned from the deployment manifest (e.g. to keep a client secret out of the database, or to enforce SSO in an immutable infrastructure setup).

| Variable                        | Default                | Description                                                                   |
| ------------------------------- | ---------------------- | ----------------------------------------------------------------------------- |
| `OIDC_ENABLED`                  | `false`                | Enable OIDC single sign-on                                                    |
| `OIDC_CLIENT_ID`                | _(empty)_              | OIDC client identifier                                                        |
| `OIDC_CLIENT_SECRET`            | _(empty)_              | OIDC client secret                                                            |
| `OIDC_ISSUER`                   | _(empty)_              | Provider issuer, or its full discovery URL (`…/.well-known/openid-configuration`); former name `OIDC_DISCOVERY_URL` |
| `OIDC_REDIRECT_URI`             | _(empty)_              | Callback URL (`https://<host>/api/auth/oidc/callback`)                        |
| `OIDC_SCOPE`                    | `openid email profile` | Requested scopes; former name `OIDC_SCOPES`                                   |
| `OIDC_ONLY`                     | `false`                | Refuse local accounts; sign-in through OIDC only; former name `OIDC_LOCAL_LOGIN_DISABLED` |
| `OIDC_LOGOUT_ENABLED`           | `false`                | RP-initiated logout: also end the session at the provider on sign-out         |
| `OIDC_POST_LOGOUT_REDIRECT_URI` | _(empty)_              | Page the provider redirects to after logout (e.g. `https://<host>/login`)     |
| `SMTP_ENABLED`                  | `false`                | Enable e-mail notifications                                                   |
| `SMTP_HOST`                     | `localhost`            | SMTP relay host                                                               |
| `SMTP_PORT`                     | `587`                  | SMTP relay port                                                               |
| `SMTP_USERNAME`                 | _(empty)_              | SMTP username (empty = no authentication)                                     |
| `SMTP_PASSWORD`                 | _(empty)_              | SMTP password                                                                 |
| `SMTP_FROM`                     | _(empty)_              | Sender address; former name `SMTP_FROM_EMAIL`                                 |
| `SMTP_RECIPIENTS`               | _(empty)_              | Recipient of the notifications; former name `SMTP_RECIPIENT_EMAIL`            |
| `SMTP_SECURITY`                 | _(empty)_              | `none`, `starttls` or `tls`; sets both flags below and takes precedence over them |
| `SMTP_USE_TLS`                  | `false`                | Implicit TLS (SMTPS, usually port 465)                                        |
| `SMTP_USE_STARTTLS`             | `true`                 | STARTTLS upgrade (usually port 587)                                           |
| `SMTP_ALERT_ACTIONS`            | _(empty)_              | Comma-separated actions to alert on, e.g. `login,logout,delete` (empty = all) |
| `SMTP_ALERT_RESOURCES`          | _(empty)_              | Comma-separated resource types to alert on (empty = all)                      |
| `SMTP_ALERT_STATUSES`           | _(empty)_              | Comma-separated statuses to alert on, e.g. `failure` (empty = all)            |

Former variable names are still read, so existing deployments keep working; when both are set, the standard name wins.

See [OIDC & Mail Connectors](oidc-mail.md) for behaviour details and safety guarantees.
