# Notes de mise à jour

Ce qu'il faut vérifier avant de passer à une nouvelle version majeure. La liste complète des changements est dans les [versions publiées](https://github.com/cyr-ius/powerdns-ui/releases).

## Après la version 6.0.0

- Les **enregistrements Lua** et les **catalogues Consumer** sont réservés aux super administrateurs. Un administrateur de compte ne peut plus activer ni écrire d'enregistrements `LUA`, écrire des enregistrements génériques `TYPEnnn`, ni créer ou modifier un Consumer.
- Les enregistrements `LUA` et les catalogues Consumer existants continuent de fonctionner. Contrôlez ceux qu'un administrateur de compte a créés : un enregistrement Lua exécute du code sur le serveur PowerDNS, et un Consumer laisse son primaire créer des zones.
- Un jeton d'accès personnel ne peut plus créer un autre jeton : connectez-vous à l'interface pour en créer un.
- Un compte SSO nommé comme `ADMIN_USERNAME` n'est plus promu super administrateur au démarrage, ni créé à sa première connexion. Si vous comptiez dessus, donnez le rôle depuis un autre compte super administrateur.
- Les exemples Compose ne publient l'interface que sur `127.0.0.1`. Si vous les recopiez, définissez `DOCKER_PUBLISH_ADDRESS` pour la publier ailleurs.
- Passez PowerDNS en 5.1.8 : les versions jusqu'à 5.1.5 ont une vulnérabilité connue.

## Version 6

**Sauvegardez d'abord la base.** Le schéma est migré au démarrage, et les secrets OIDC et SMTP enregistrés en clair sont chiffrés.

### À vérifier avant la mise à jour

| Votre installation | Ce qu'il faut faire |
| --- | --- |
| `SECRET_KEY` est définie | Elle doit faire au moins 32 octets, sinon **l'application ne démarre pas**. Générez-en une avec `openssl rand -base64 48` ; la changer déconnecte tout le monde. |
| `SECRET_KEY` n'est pas définie | Conservez le volume de `DATA_DIR` : la clé générée s'y trouve, et elle chiffre maintenant aussi les secrets OIDC et SMTP. |
| Un reverse proxy termine le TLS | Renseignez [`TRUSTED_PROXIES`](configuration/rate-limiting.md), sinon le cookie de session n'est pas marqué `Secure` et l'en-tête HSTS n'est pas envoyé. |
| Authentification unique OIDC | Le document de découverte doit nommer l'émetteur configuré, sinon la connexion est refusée. |
| Alertes par e-mail en TLS ou STARTTLS | Le certificat du relais est vérifié. Pour une autorité interne, définissez `SSL_CERT_FILE`. |
| Clients ACME | Ils doivent utiliser l'identifiant de serveur `localhost`. |
| Supervision ou scripts | `GET /api/health` ne donne plus la version, et `GET /api/info` demande une session ou un jeton. |
| Règles syslog | Une valeur qui contient un espace, `=` ou `"` est maintenant entre guillemets. |
| `init_pdns_schema.py` | Il n'a plus de mot de passe par défaut : définissez `MARIADB_PASSWORD` ou utilisez `--password`. |

### Ce qui change à l'usage

- Réinitialiser un mot de passe révoque les jetons d'accès personnels de l'utilisateur.
- Supprimer une zone, ou la donner à un autre compte, révoque ses clés ACME.
- Un corps de requête de plus de 2 Mio est refusé (import d'un fichier de zone : 10 Mio), tout comme `$GENERATE` dans un fichier de zone.

### Après la mise à jour

Renouvelez le client secret OIDC et le mot de passe SMTP : les anciennes sauvegardes les contiennent encore en clair.

### Revenir en arrière

La version précédente ne sait pas lire les secrets chiffrés. Restaurez la sauvegarde, ou saisissez de nouveau les deux secrets. Voir [comment ils sont chiffrés](configuration/oidc-mail.md).
