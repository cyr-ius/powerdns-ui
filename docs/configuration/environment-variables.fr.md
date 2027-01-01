# Variables d'environnement

Chaque variable peut aussi être définie dans un fichier `.env` du répertoire de travail : [`.env.example`](https://github.com/cyr-ius/powerdns-ui/blob/master/.env.example) les liste toutes avec leurs valeurs par défaut.

## Général

| Variable                          | Défaut                              | Description                                                                                                                |
| --------------------------------- | ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `ADMIN_USERNAME`                  | `admin`                             | Nom du compte super administrateur créé au démarrage                                                                       |
| `SECRET_KEY`                      | _(vide)_                            | Clé de signature des JWT, qui chiffre aussi les [secrets OIDC et SMTP](oidc-mail.md), d'au moins 32 octets (l'application refuse de démarrer avec une clé plus courte) ; sans valeur, une clé aléatoire est générée et conservée dans `DATA_DIR`                         |
| `SECRET_KEY_FILE`                 | `DATA_DIR/.secret_key`              | Fichier qui conserve la clé générée, quand `SECRET_KEY` n'est pas définie                                                  |
| `TOKEN_EXPIRE_MINUTES`            | `480`                               | Durée de validité d'une session (minutes) ; ancien nom `ACCESS_TOKEN_EXPIRE_MINUTES`, toujours lu                          |
| `PDNS_AUTH_API_URL`               | `http://pdns:8081`                  | URL de l'API REST de PowerDNS                                                                                              |
| `PDNS_AUTH_API_KEY`               | **obligatoire**                     | Clé d'API de PowerDNS (`api-key` dans pdns.conf) ; l'application refuse de démarrer sans elle                              |
| `DATABASE_URL`                    | `sqlite+aiosqlite:///…/database.db` | Base de données de l'interface : SQLite (`sqlite+aiosqlite://`) ou MySQL/MariaDB (`mysql+aiomysql://`) ; le schéma est migré au démarrage |
| `DATABASE_ECHO`                   | `false`                             | Journalise chaque requête SQL, sans ses valeurs (débogage uniquement)                                                      |
| `DATA_DIR`                        | `/var/lib/powerdns-ui`              | Répertoire des données (SQLite)                                                                                            |
| `LOG_LEVEL`                       | `INFO`                              | Niveau des logs (`DEBUG`, `INFO`, `WARNING`, `ERROR`)                                                                      |
| `SWAGGER_ENABLED`                 | `false`                             | Expose l'interface Swagger (`/api/docs`) et le schéma OpenAPI                                                              |
| `API_KEYS_ENABLED`                | `true`                              | Autorise les jetons d'accès personnels ; à `false`, l'API les refuse et l'interface masque leur gestion                    |
| `UPDATE_CHECK_ENABLED`            | `true`                              | Demande à GitHub la dernière version (page À propos) ; l'appel est fait par le backend, à travers `HTTPS_PROXY`            |
| `AUDIT_RETENTION_DAYS`            | `0`                                 | Supprime les entrées d'audit plus anciennes que ce nombre de jours ; `0` les garde toutes                                  |
| `AUDIT_MAX_EVENTS`                | `0`                                 | Ne garde que les entrées d'audit les plus récentes ; `0` les garde toutes                                                  |
| `WEB_CONCURRENCY`                 | `1`                                 | Nombre de workers Uvicorn ; augmentez-le pour plus de charge (l'état est partagé par la base)                              |
| `APP_VERSION`                     | `1.0.0`                             | Version de l'application (injectée par `--build-arg VERSION=x.y.z`)                                                        |
| `TRUSTED_PROXIES`                 | _(vide)_                            | IP ou CIDR des proxys, séparés par des virgules, dont les `X-Forwarded-For` et `X-Forwarded-Proto` sont acceptés (nécessaire au cookie `Secure` derrière un proxy TLS) : voir [Limitation de débit et reverse proxy](rate-limiting.md) |
| `RATE_LIMIT_ENABLED`              | `true`                              | Active la limitation de débit par IP sur les routes `/api/*` (compteurs partagés par la base)                              |
| `RATE_LIMIT_MAX_REQUESTS`         | `300`                               | Nombre maximal de requêtes par IP dans la fenêtre globale                                                                  |
| `RATE_LIMIT_WINDOW_SECONDS`       | `60`                                | Durée de la fenêtre globale (secondes)                                                                                     |
| `RATE_LIMIT_AUTH_MAX_REQUESTS`    | `10`                                | Nombre maximal de tentatives de connexion par IP dans la fenêtre de connexion ; ancien nom `RATE_LIMIT_LOGIN_MAX_ATTEMPTS`, toujours lu |
| `RATE_LIMIT_LOGIN_ACCOUNT_MAX_ATTEMPTS` | `50`                          | Nombre maximal de tentatives de connexion par compte dans la fenêtre de connexion, toutes adresses confondues              |
| `RATE_LIMIT_LOGIN_WINDOW_SECONDS` | `300`                               | Durée de la fenêtre de connexion (secondes)                                                                                |
| `RATE_LIMIT_LOGIN_PATH`           | `/api/auth/login`                   | Chemin soumis au budget de connexion, plus strict                                                                          |

## Connecteurs OIDC et e-mail {#oidc-mail-connectors}

Les deux connecteurs se configurent entièrement depuis les écrans de paramètres et sont enregistrés en base : aucune variable d'environnement n'est indispensable. Toute variable ci-dessous **remplace** la valeur enregistrée et s'affiche en lecture seule dans l'interface. Vous pouvez ainsi figer tout ou partie de la configuration depuis le manifeste de déploiement (par exemple pour garder un secret client hors de la base, ou imposer le SSO dans une infrastructure immuable).

| Variable                        | Défaut                 | Description                                                                   |
| ------------------------------- | ---------------------- | ----------------------------------------------------------------------------- |
| `OIDC_ENABLED`                  | `false`                | Active l'authentification unique OIDC                                         |
| `OIDC_CLIENT_ID`                | _(vide)_               | Identifiant du client OIDC                                                    |
| `OIDC_CLIENT_SECRET`            | _(vide)_               | Secret du client OIDC                                                         |
| `OIDC_ISSUER`                   | _(vide)_               | Issuer du fournisseur, ou l'URL complète de son document de découverte (`…/.well-known/openid-configuration`) ; ancien nom `OIDC_DISCOVERY_URL` |
| `OIDC_REDIRECT_URI`             | _(vide)_               | URL de retour (`https://<hôte>/api/auth/oidc/callback`)                       |
| `OIDC_SCOPE`                    | `openid email profile` | Scopes demandés ; ancien nom `OIDC_SCOPES`                                    |
| `OIDC_ONLY`                     | `false`                | Refuse les comptes locaux : connexion par OIDC uniquement ; ancien nom `OIDC_LOCAL_LOGIN_DISABLED` |
| `OIDC_LOGOUT_ENABLED`           | `false`                | Déconnexion initiée par l'application : la session est aussi fermée chez le fournisseur |
| `OIDC_POST_LOGOUT_REDIRECT_URI` | _(vide)_               | Page vers laquelle le fournisseur redirige après la déconnexion (par exemple `https://<hôte>/login`) |
| `SMTP_ENABLED`                  | `false`                | Active les notifications par e-mail                                           |
| `SMTP_HOST`                     | `localhost`            | Hôte du relais SMTP                                                           |
| `SMTP_PORT`                     | `587`                  | Port du relais SMTP                                                           |
| `SMTP_USERNAME`                 | _(vide)_               | Utilisateur SMTP (vide = pas d'authentification)                              |
| `SMTP_PASSWORD`                 | _(vide)_               | Mot de passe SMTP                                                             |
| `SMTP_FROM`                     | _(vide)_               | Adresse de l'expéditeur ; ancien nom `SMTP_FROM_EMAIL`                        |
| `SMTP_RECIPIENTS`               | _(vide)_               | Destinataire des notifications ; ancien nom `SMTP_RECIPIENT_EMAIL`            |
| `SMTP_SECURITY`                 | _(vide)_               | `none`, `starttls` ou `tls` ; règle les deux options ci-dessous et passe avant elles |
| `SMTP_USE_TLS`                  | `false`                | TLS implicite (SMTPS, en général port 465)                                    |
| `SMTP_USE_STARTTLS`             | `true`                 | Passage en STARTTLS (en général port 587)                                     |
| `SMTP_ALERT_ACTIONS`            | _(vide)_               | Actions qui déclenchent une alerte, séparées par des virgules, par exemple `login,logout,delete` (vide = toutes) |
| `SMTP_ALERT_RESOURCES`          | _(vide)_               | Types de ressources qui déclenchent une alerte, séparés par des virgules (vide = tous) |
| `SMTP_ALERT_STATUSES`           | _(vide)_               | Statuts qui déclenchent une alerte, séparés par des virgules, par exemple `failure` (vide = tous) |

Les anciens noms de variables restent lus : les déploiements existants continuent de fonctionner. Si l'ancien et le nouveau nom sont définis tous les deux, le nouveau l'emporte.

Voir [Connecteurs OIDC et e-mail](oidc-mail.md) pour le fonctionnement détaillé et les garanties de sécurité.
