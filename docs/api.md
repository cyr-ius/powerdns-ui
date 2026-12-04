# API Reference

PowerDNS UI's backend is a FastAPI application, and interactive API documentation is generated automatically from the running instance — this documentation site does not duplicate the endpoint reference, it links to it.

## Swagger UI

- **http://localhost:8080/api/docs**

The OpenAPI schema declares the Bearer scheme used by [Personal Access Tokens](features/acme-pat.md#personal-access-tokens-pat), so you can authorize Swagger UI's "Try it out" requests with a token generated from your profile.

The Swagger UI and the OpenAPI schema are only served with [`SWAGGER_ENABLED=true`](configuration/environment-variables.md): keep them disabled in production deployments where you don't want the API surface publicly documented.

## Authentication schemes

| Scheme                | Header                                      | Scope                                  | Details                                                    |
| --------------------- | ------------------------------------------- | -------------------------------------- | ---------------------------------------------------------- |
| Personal Access Token | `Authorization: Bearer <token>`             | Same permissions as the issuing user   | [ACME Keys & Personal Access Tokens](features/acme-pat.md) |
| ACME Key              | `X-API-Key: <key>`                          | Scoped to specific zone(s)             | [ACME Keys & Personal Access Tokens](features/acme-pat.md) |
| Session cookie        | Set on `/api/auth/login` (or OIDC callback) | Same permissions as the logged-in user | Used by the web interface itself                           |

## Health check

`GET /api/health` is exempt from the [rate limiter](configuration/rate-limiting.md) and requires no authentication — use it for container liveness/readiness probes.

## Pagination

The lists relayed from PowerDNS accept these optional query parameters:

| Parameter | Default | Description                                                         |
| --------- | ------- | ------------------------------------------------------------------- |
| `offset`  | `0`     | Number of items to skip                                             |
| `limit`   | _(all)_ | Page size, from 1 to 1000; without it, every item is returned       |
| `q`       | _(none)_| Keep the items whose name contains this text (case ignored)         |
| `sort`    | _(name)_| Column to sort by, among those of the list (see below)              |
| `order`   | `asc`   | `asc` or `desc`                                                     |

The items are sorted by name, or by the `sort` column (items of equal value stay in name order); a column the list does not offer is refused with `422`. The `X-Total-Count` response header gives the number of items matching `q`, all pages included. For a user who is not a super admin, it only counts the items they may see.

Paginated lists: `/api/zones`, `/api/catalogues`, `/api/catalogues/{zone_id}/members`, `/api/catalogues/consumers`, `/api/catalogues/consumers/{zone_id}/members`, `/api/tsigkeys`, `/api/autoprimaries`, `/api/networks`, `/api/views` and `/api/views/{view}`.

Sort columns: `name`, `kind`, `serial`, `dnssec` for `/api/zones`; `name`, `kind` (and `masters` for a consumer) for the members of a catalog; `name`, `algorithm`, `id` for `/api/tsigkeys`; `ip`, `nameserver`, `account` for `/api/autoprimaries`; `network`, `view` for `/api/networks`; `name` for `/api/views/{view}`.

The audit log (`GET /api/admin/audit`) is paginated by `skip` and `limit`, newest first; it also takes `sort` (`created_at`, `username`, `action`, `resource_type`, `resource_id`, `ip_address` or `status`) and `order`.

```bash
curl -s -D - -H "Authorization: Bearer $TOKEN" \
  "https://dns.example.com/api/zones?offset=50&limit=50&q=example"
```
