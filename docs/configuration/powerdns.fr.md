# Configuration de PowerDNS

PowerDNS UI est un client de l'API REST de PowerDNS Authoritative : il n'accède jamais directement à la base de PowerDNS. L'API doit être activée et joignable depuis le conteneur PowerDNS UI.

## Activer l'API REST

Dans `pdns.conf` :

```ini
webserver=yes
webserver-address=0.0.0.0
webserver-port=8081
webserver-allow-from=127.0.0.1,172.16.0.0/12,192.168.0.0/16
api=yes
api-key=<the value of PDNS_AUTH_API_KEY>
```

`webserver-allow-from` doit inclure le réseau de PowerDNS UI (par exemple le réseau bridge de Docker Compose). Indiquez ce point d'accès à PowerDNS UI avec [`PDNS_AUTH_API_URL` et `PDNS_AUTH_API_KEY`](environment-variables.md).

## Mode primaire (NOTIFY) {#primary-mode-notify}

Le bouton **Notifier les esclaves** d'une zone `Master` demande à PowerDNS d'envoyer un `NOTIFY` à ses secondaires. PowerDNS n'envoie de notifications que s'il fonctionne en primaire : activez donc le mode primaire :

```ini
primary=yes
```

Ou en ligne de commande : `--primary=yes`. Sans cette option, le bouton **Notifier les esclaves** ne fonctionne pas : PowerDNS n'envoie aucun `NOTIFY`, et les secondaires ne récupèrent les changements qu'à leur prochain rafraîchissement SOA.

!!! note
    `primary=yes` est un réglage du **serveur** : il active le fonctionnement en primaire de PowerDNS (envoi des messages `NOTIFY`). Il n'a rien à voir avec le **type** d'une zone (`Master`/`Slave`, `Primary`/`Secondary`, `Native`), qui se définit zone par zone. Il ne change pas le type des zones existantes, et le même serveur peut toujours héberger des zones secondaires ou natives.

## Vues et réseaux DNS (backend LMDB uniquement) {#dns-views-and-networks-lmdb-backend-only}

Les [vues DNS](../features/views-networks.md) et les [réseaux](../features/views-networks.md) sont une fonction de PowerDNS propre au backend LMDB (DNS split-horizon). Pour les utiliser, PowerDNS doit tourner avec le backend `lmdb` et les vues activées :

```ini
launch=lmdb
lmdb-filename=/var/lib/powerdns/pdns.lmdb
views=yes
```

!!! note
    Les menus **Vues** et **Réseaux** n'apparaissent dans PowerDNS UI que si le backend détecté est `lmdb`. Avec tout autre backend (`gmysql` par exemple), ils sont masqués automatiquement.

## Enregistrements Lua {#lua-records}

Pour que les [enregistrements Lua](../features/lua-records.md) puissent être activés depuis PowerDNS UI, activez-les aussi au niveau du serveur :

```ini
enable-lua-records=yes
# PowerDNS >= 5.1 : nécessaire pour écrire des enregistrements LUA par l'API, AXFR/IXFR ou DNS Update
enable-lua-record-updates=yes
```

Sans `enable-lua-record-updates=yes`, la résolution des enregistrements Lua existants continue de fonctionner, mais PowerDNS UI (comme tout autre client) ne peut pas en écrire de nouveaux.

## Logs structurés (page Journal d'audit)

Pour que la page [Journal d'audit](../administration/audit-log.md) découpe les logs de PowerDNS (horodatage, niveau, sous-système, message) au lieu d'afficher du texte brut, activez les logs structurés :

```ini
logging-structured=yes
loglevel=6
loglevel-show=yes
```

- `logging-structured=yes` fait produire à PowerDNS des lignes structurées `key="value"` au lieu de texte libre.
- `loglevel=6` (ou plus) donne un niveau de détail utile : en dessous, la plupart des entrées `Info` et `Notice` sont omises.
- `loglevel-show=yes` ajoute le champ `prio` (niveau) à chaque ligne, qui sert à colorer les entrées selon leur gravité.

Voir [Journal d'audit : logs PowerDNS](../administration/audit-log.md#pdns-logs) pour le détail.

## Backend gmysql

Si PowerDNS utilise le backend `gmysql`, le schéma de la base doit exister avant le démarrage de PowerDNS. PowerDNS UI fournit un script pour le créer : voir [Backend MariaDB (gmysql)](mariadb.md).
