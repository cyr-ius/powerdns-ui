# Rate Limiting & Reverse Proxy

## Rate limiter

The backend applies a **fixed-window rate limiter** to every `/api/*` route. The health probe `/api/health` is exempt so container orchestration (liveness/readiness checks) is never blocked.

Two independent budgets are enforced per client IP:

- a **global** budget — `RATE_LIMIT_MAX_REQUESTS` requests per `RATE_LIMIT_WINDOW_SECONDS`;
- a stricter **login** budget on `RATE_LIMIT_LOGIN_PATH` — `RATE_LIMIT_AUTH_MAX_REQUESTS` attempts per `RATE_LIMIT_LOGIN_WINDOW_SECONDS`, to slow credential brute-forcing.

A third budget counts the login attempts **per account**, from all addresses together: `RATE_LIMIT_LOGIN_ACCOUNT_MAX_ATTEMPTS` per `RATE_LIMIT_LOGIN_WINDOW_SECONDS`. It slows an attack spread over many addresses. Once it is used up, the user also has to wait for the end of the window: keep it well above the budget per address, so that a single client cannot lock a user out. Password changes have a budget of the same size, counted apart.

Throttled requests receive `429 Too Many Requests` with a `Retry-After` header before reaching any route handler. The counters are kept in the database (table `ratelimitcounter`) and expired ones are swept periodically.

See [Environment Variables](environment-variables.md) for the full list of `RATE_LIMIT_*` settings, including how to disable the limiter entirely with `RATE_LIMIT_ENABLED=false`.

!!! note "Shared between workers"
    The counters live in the database, so each budget holds whatever the number of Uvicorn workers, and across replicas that share the same `DATABASE_URL`. Every throttled `/api/*` request costs one small database write.

## Behind a reverse proxy

Set `TRUSTED_PROXIES` to the reverse proxy's IPs/CIDRs, e.g.:

```bash
TRUSTED_PROXIES=10.0.0.0/8,172.16.0.0/12
```

`X-Forwarded-For` is honoured **only** when the direct TCP peer matches one of these ranges; otherwise it is ignored, to prevent IP spoofing by clients that set the header themselves. When `TRUSTED_PROXIES` is left empty, all clients behind the proxy share the proxy's own IP as the rate-limit key — meaning they will all count against the same budget.

`X-Forwarded-Proto` follows the same rule: it tells that the browser uses HTTPS, which marks the session cookie `Secure` and sends the HSTS header. **Behind a proxy that terminates TLS, set `TRUSTED_PROXIES`**, otherwise both are missing.

## Request size

A request body larger than 2 MiB is refused with `413`, like the default limit of the PowerDNS API. Only the zone file import accepts more: 10 MiB, without the `$GENERATE` directive.
