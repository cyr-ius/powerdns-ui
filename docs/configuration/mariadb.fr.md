# Backend MariaDB (gmysql)

Quand PowerDNS utilise le backend `gmysql`, le schéma de la base doit exister **avant** le démarrage du serveur. Le conteneur PowerDNS UI embarque le schéma officiel de PowerDNS et fournit un script à lancer une fois pour l'appliquer.

## Quand le lancer

- **Premier déploiement** : avant le tout premier démarrage de `pdns`.
- **Après avoir recréé le volume de la base** : le schéma disparaît avec les données.

!!! info "Idempotent"
    Le script est idempotent : si la table `domains` existe déjà, il s'arrête aussitôt sans rien modifier. Vous pouvez donc le relancer sans risque, par exemple comme conteneur d'initialisation.

## Utilisation

```text
python init_pdns_schema.py --host HOST [options]

required:
  --host HOST          MariaDB host

optional:
  --port PORT          MariaDB port           (default: 3306)
  --user USER          MariaDB user           (default: powerdns)
  --password PASSWORD  MariaDB password       (required, default: $MARIADB_PASSWORD)
  --database DATABASE  MariaDB database       (default: powerdns)
  --schema FILE_OR_URL SQL schema to apply (see below)
```

### Avec `docker compose run` (une seule fois, avant ou après `up`)

```bash
docker compose run --rm pdns-ui \
  python /app/backend/scripts/init_pdns_schema.py \
  --host pdns-db --password "$MARIADB_PASSWORD"
```

### En développement local

```bash
python backend/scripts/init_pdns_schema.py \
  --host localhost --user powerdns --password "$MARIADB_PASSWORD" --database powerdns
```

## `--schema` : fichier SQL personnalisé

Sans `--schema`, le script utilise le fichier embarqué dans l'image (`/var/lib/powerdns/schema.sql`), puis à défaut `docker/pdns_schema.sql` dans le dépôt.

Vous pouvez le remplacer par :

| Valeur passée                           | Comportement                                                                                                  |
| --------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| Chemin local (`/tmp/my.sql`)            | Lit directement le fichier                                                                                    |
| URL complète (`https://…/schema.mysql.sql`) | Télécharge puis applique le fichier                                                                       |
| Nom de fichier seul (`schema.mysql.sql`) | Télécharge le fichier depuis le [dépôt GitHub de PowerDNS](https://github.com/PowerDNS/pdns/tree/master/modules/gmysqlbackend) |

```bash
# Un fichier précis du dépôt GitHub de PowerDNS (branche master)
docker exec pdns-ui \
  python /app/backend/scripts/init_pdns_schema.py \
  --host pdns-db --password "$MARIADB_PASSWORD" \
  --schema schema.mysql.sql
```

### Exemple de sortie

```text
INFO: Connecting to MariaDB powerdns@pdns-db:3306/powerdns ...
INFO: Using bundled schema: /var/lib/powerdns/schema.sql
INFO: PDNS schema successfully created in 'powerdns'.
```

## Ordre de démarrage recommandé

```text
pdns-db  →  init_pdns_schema  →  pdns  →  pdns-ui
```
