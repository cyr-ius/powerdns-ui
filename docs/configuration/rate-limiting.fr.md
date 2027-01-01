# Limitation de débit et reverse proxy

## Limitation de débit

Le backend applique une **limitation de débit à fenêtre fixe** à toutes les routes `/api/*`. La sonde de santé `/api/health` en est exemptée, pour ne jamais bloquer l'orchestrateur de conteneurs (contrôles liveness et readiness).

Deux budgets indépendants s'appliquent à chaque IP cliente :

- un budget **global** : `RATE_LIMIT_MAX_REQUESTS` requêtes par période de `RATE_LIMIT_WINDOW_SECONDS` ;
- un budget de **connexion** plus strict sur `RATE_LIMIT_LOGIN_PATH` : `RATE_LIMIT_AUTH_MAX_REQUESTS` tentatives par période de `RATE_LIMIT_LOGIN_WINDOW_SECONDS`, pour freiner les attaques par force brute sur les mots de passe.

Un troisième budget compte les tentatives de connexion **par compte**, toutes adresses confondues : `RATE_LIMIT_LOGIN_ACCOUNT_MAX_ATTEMPTS` par période de `RATE_LIMIT_LOGIN_WINDOW_SECONDS`. Il freine une attaque répartie sur de nombreuses adresses. Une fois ce budget épuisé, l'utilisateur doit lui aussi attendre la fin de la fenêtre : gardez-le nettement au-dessus du budget par adresse, pour qu'un seul client ne puisse pas bloquer un utilisateur. Les changements de mot de passe ont un budget de même taille, compté à part.

Une requête au-delà du budget reçoit `429 Too Many Requests` avec un en-tête `Retry-After`, avant d'atteindre la moindre route. Les compteurs sont conservés en base (table `ratelimitcounter`) et les compteurs expirés sont purgés régulièrement.

Voir [Variables d'environnement](environment-variables.md) pour la liste complète des réglages `RATE_LIMIT_*`, dont `RATE_LIMIT_ENABLED=false` pour désactiver entièrement la limitation.

!!! note "Partagé entre les workers"
    Les compteurs sont en base : chaque budget tient quel que soit le nombre de workers Uvicorn, et même entre plusieurs instances qui partagent la même `DATABASE_URL`. Chaque requête `/api/*` contrôlée coûte une petite écriture en base.

## Derrière un reverse proxy

Renseignez dans `TRUSTED_PROXIES` les IP ou CIDR du reverse proxy, par exemple :

```bash
TRUSTED_PROXIES=10.0.0.0/8,172.16.0.0/12
```

`X-Forwarded-For` n'est pris en compte **que** si le pair TCP direct appartient à l'une de ces plages ; sinon il est ignoré, pour empêcher un client de falsifier son IP en envoyant lui-même l'en-tête. Si `TRUSTED_PROXIES` reste vide, tous les clients derrière le proxy partagent l'IP du proxy comme clé de limitation : ils consomment tous le même budget.

`X-Forwarded-Proto` suit la même règle : il indique que le navigateur utilise HTTPS, ce qui marque le cookie de session `Secure` et envoie l'en-tête HSTS. **Derrière un proxy qui termine le TLS, renseignez `TRUSTED_PROXIES`**, sinon les deux manquent.

## Taille des requêtes

Une requête dont le corps dépasse 2 Mio est refusée avec `413`, comme la limite par défaut de l'API PowerDNS. Seul l'import d'un fichier de zone accepte plus : 10 Mio, sans la directive `$GENERATE`.
