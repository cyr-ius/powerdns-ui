# Démarrage rapide

Le plus simple pour lancer PowerDNS UI est Docker Compose, à côté d'un conteneur PowerDNS Authoritative Server.

## Docker Compose

Les deux conteneurs partagent la clé d'API de PowerDNS, qui n'a pas de valeur par défaut : générez-la dans un fichier `.env` placé à côté de `docker-compose.yaml`, lisible par vous seul.

```bash
(umask 077 && printf 'PDNS_AUTH_API_KEY=%s\n' "$(openssl rand -hex 32)" > .env)
```

```yaml title="docker-compose.yaml"
services:
  pdns:
    image: powerdns/pdns-auth-51:5.1.8
    restart: unless-stopped
    volumes:
      - powerdns_data:/var/lib/powerdns
    ports:
      - 53:53
      - 53:53/udp
    command:
      - "--api=yes"
      - "--api-key=${PDNS_AUTH_API_KEY:?set PDNS_AUTH_API_KEY in .env}"
      - "--primary=yes"
      - "--webserver=yes"
      - "--webserver-address=0.0.0.0"
      - "--webserver-port=8081"
      - "--webserver-allow-from=127.0.0.0/8,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16"
      - "--loglevel=6"
      - "--loglevel-show=yes"
      - "--logging-structured=yes"

  pdns-ui:
    image: ghcr.io/cyr-ius/powerdns-ui:latest
    restart: unless-stopped
    depends_on: [pdns]
    environment:
      # Le mot de passe admin est généré par la CLI (python -m app.cli
      # reset-password), jamais écrit dans les logs. Sans SECRET_KEY, une clé
      # aléatoire est générée et conservée dans DATA_DIR.
      - PDNS_AUTH_API_URL=http://pdns:8081
      - PDNS_AUTH_API_KEY=${PDNS_AUTH_API_KEY:?set PDNS_AUTH_API_KEY in .env}
    volumes:
      - powerdns-ui_data:/var/lib/powerdns-ui
    ports:
      - 127.0.0.1:8000:8000

volumes:
  powerdns_data:
  powerdns-ui_data:
```

```bash
docker compose up -d
```

Ouvrez ensuite **http://localhost:8000**. L'interface est en HTTP simple, publiée sur cette machine seulement : pour y accéder d'ailleurs, placez-la [derrière un reverse proxy](configuration/rate-limiting.md) qui termine le TLS.

!!! tip "Première connexion"
    Le compte `admin` est créé sans mot de passe : générez-en un avec la ligne de commande, puis connectez-vous avec. L'application vous demande de choisir votre propre mot de passe à la première connexion.

    ```bash
    docker compose exec -u powerdns-ui pdns-ui python -m app.cli reset-password admin
    ```

    La même commande réinitialise un mot de passe oublié (`reset-password <utilisateur>`, pour un compte local). Le mot de passe s'affiche uniquement dans le terminal, jamais dans les logs.

## Construire l'image depuis les sources

Pour construire l'image vous-même au lieu de télécharger `ghcr.io/cyr-ius/powerdns-ui` :

```bash
# Avec une version explicite
docker build --build-arg VERSION=1.2.0 -t powerdns-ui .

# Sans version (1.0.0 par défaut)
docker build -t powerdns-ui .
```

## Étapes suivantes

- Vérifiez que l'API REST de PowerDNS est joignable et bien configurée : voir [Configuration de PowerDNS](configuration/powerdns.md).
- Parcourez les [variables d'environnement](configuration/environment-variables.md) pour régler l'authentification, la limitation de débit et les connecteurs.
- Si PowerDNS utilise le backend `gmysql`, initialisez d'abord son schéma : voir [Backend MariaDB](configuration/mariadb.md).
- PowerDNS UI derrière un reverse proxy ? Voir [Limitation de débit et reverse proxy](configuration/rate-limiting.md) pour le réglage `TRUSTED_PROXIES`.
