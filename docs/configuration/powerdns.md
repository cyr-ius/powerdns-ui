# PowerDNS Configuration

PowerDNS UI is a client of the PowerDNS Authoritative REST API — it never accesses the PowerDNS database directly. The API must be enabled and reachable from the PowerDNS UI container.

## Enable the REST API

In `pdns.conf`:

```ini
webserver=yes
webserver-address=0.0.0.0
webserver-port=8081
webserver-allow-from=127.0.0.1,172.16.0.0/12,192.168.0.0/16
api=yes
api-key=<the value of PDNS_AUTH_API_KEY>
```

`webserver-allow-from` must include the network PowerDNS UI runs on (e.g. the Docker Compose bridge network). Point PowerDNS UI at this endpoint with [`PDNS_AUTH_API_URL` and `PDNS_AUTH_API_KEY`](environment-variables.md).

## Primary mode (NOTIFY)

The **Notify slaves** button of a `Master` zone asks PowerDNS to send a `NOTIFY` to its secondaries. PowerDNS only sends notifications when it runs as a primary, so enable primary support:

```ini
primary=yes
```

Or on the command line: `--primary=yes`. Without it, the **Notify slaves** button does not work: PowerDNS sends no `NOTIFY`, and the secondaries only pick up changes at their next SOA refresh.

!!! note
    `primary=yes` is a **server** setting: it turns on the primary operation of PowerDNS (sending `NOTIFY` messages). It has nothing to do with the **kind** of a zone (`Master`/`Slave`, `Primary`/`Secondary`, `Native`), which is set zone by zone. It does not change the kind of the existing zones, and the same server can still host secondary or native zones.

## DNS Views and Networks (LMDB backend only)

[DNS Views](../features/views-networks.md) and [Networks](../features/views-networks.md) are an LMDB-specific PowerDNS feature (split-horizon DNS). To use them, PowerDNS must run with the `lmdb` backend and views enabled:

```ini
launch=lmdb
lmdb-filename=/var/lib/powerdns/pdns.lmdb
views=yes
```

!!! note
    The **Views** and **Networks** menus only appear in the PowerDNS UI interface if the detected backend is `lmdb`. With any other backend (e.g. `gmysql`), these menus are hidden automatically.

## Lua Records

To allow [Lua Records](../features/lua-records.md) to be activated from PowerDNS UI, enable them at the server level too:

```ini
enable-lua-records=yes
# PowerDNS >= 5.1: required to allow writes to LUA records via the API, AXFR/IXFR or DNS Update
enable-lua-record-updates=yes
```

Without `enable-lua-record-updates=yes`, resolution of existing Lua records keeps working, but PowerDNS UI (and any other client) will not be able to write new ones.

## Structured logging (Audit Log page)

To let the [Audit Log](../administration/audit-log.md) page parse PowerDNS's own log entries (timestamp, level, subsystem, message) instead of showing raw text, enable structured logging:

```ini
logging-structured=yes
loglevel=6
loglevel-show=yes
```

- `logging-structured=yes` makes PowerDNS emit `key="value"` structured log lines instead of free-form text.
- `loglevel=6` (or higher) is needed for a useful level of verbosity — lower levels omit most `Info`/`Notice` entries.
- `loglevel-show=yes` includes the `prio` (level) field in each structured log line, used to color-code entries by severity.

See [Audit Log — PDNS logs](../administration/audit-log.md#pdns-logs) for details.

## gmysql backend

If PowerDNS is configured with the `gmysql` backend, the database schema must exist before PowerDNS starts. PowerDNS UI bundles a helper script for this — see [MariaDB Backend (gmysql)](mariadb.md).
