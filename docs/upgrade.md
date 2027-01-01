# Upgrade Notes

What to check before moving to a new major version. The full list of changes is in the [releases](https://github.com/cyr-ius/powerdns-ui/releases).

## After version 6.0.0

- **Lua Records** and **Consumer catalogs** are reserved to Super Admins. An account admin can no longer enable or write `LUA` records, write generic `TYPEnnn` records, or create or change a Consumer.
- Existing `LUA` records and Consumer catalogs keep working. Review those that an account admin created: a Lua record runs code on the PowerDNS server, and a Consumer lets its primary create zones.
- A personal access token can no longer create another token: sign in to the interface to create one.
- An SSO account named like `ADMIN_USERNAME` is no longer promoted to Super Admin at startup, nor created at its first login. If you relied on it, give the role from another Super Admin account.
- The Compose examples publish the interface on `127.0.0.1` only. If you copy them again, set `DOCKER_PUBLISH_ADDRESS` to publish it elsewhere.
- Update PowerDNS to 5.1.8: versions up to 5.1.5 have a known vulnerability.

## Version 6

**Back up the database first.** The schema is migrated at startup, and the OIDC and SMTP secrets stored in clear are encrypted.

### Check before the upgrade

| Your setup | What to do |
| --- | --- |
| `SECRET_KEY` is set | It must be at least 32 bytes long, otherwise **the application does not start**. Generate one with `openssl rand -base64 48`; changing it signs everyone out. |
| `SECRET_KEY` is not set | Keep the `DATA_DIR` volume: the generated key is there, and it now also encrypts the OIDC and SMTP secrets. |
| A reverse proxy terminates TLS | Set [`TRUSTED_PROXIES`](configuration/rate-limiting.md#behind-a-reverse-proxy), otherwise the session cookie is not marked `Secure` and the HSTS header is not sent. |
| SSO through OIDC | The discovery document must name the configured issuer, otherwise sign-in is refused. |
| E-mail alerts over TLS or STARTTLS | The certificate of the relay is checked. For an internal authority, set `SSL_CERT_FILE`. |
| ACME clients | They must use the server id `localhost`. |
| Monitoring or scripts | `GET /api/health` no longer gives the version, and `GET /api/info` requires a session or a token. |
| Syslog rules | A value that contains a space, `=` or `"` is now quoted. |
| `init_pdns_schema.py` | It has no default password: set `MARIADB_PASSWORD` or use `--password`. |

### What behaves differently

- Resetting a password revokes the personal access tokens of the user.
- Deleting a zone, or giving it to another account, revokes its ACME keys.
- A request body over 2 MiB is refused (zone file import: 10 MiB), and so is `$GENERATE` in a zone file.

### After the upgrade

Renew the OIDC client secret and the SMTP password: older backups still hold them in clear.

### Going back

The previous version cannot read the encrypted secrets. Restore the backup, or type both secrets again. See [how they are encrypted](configuration/oidc-mail.md).
