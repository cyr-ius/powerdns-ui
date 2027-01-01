# Clés ACME et jetons d'accès personnels

PowerDNS UI propose deux mécanismes d'identification pour l'API, avec une portée et une authentification différentes. Ne les confondez pas.

## Jetons d'accès personnels (PAT) {#personal-access-tokens-pat}

Chaque utilisateur crée ses jetons d'accès personnels depuis son profil (`/api/tokens`). La création demande la session du navigateur : un jeton ne peut pas en créer un autre. Un jeton authentifie les appels REST comme identifiant **HTTP Bearer**, avec les mêmes droits que l'utilisateur qui l'a créé :

```bash
curl -H "Authorization: Bearer <token>" https://<host>/api/zones
```

Ce schéma est déclaré dans le document OpenAPI : l'interface Swagger (`/api/docs`) peut donc autoriser ses requêtes avec un jeton. Voir [Référence de l'API](../api.md).

[`API_KEYS_ENABLED=false`](../configuration/environment-variables.md) refuse les jetons sur toutes les routes et retire entièrement leur gestion de l'interface : utile si votre organisation impose un accès par OIDC uniquement, sans identifiant de longue durée.

## Clés ACME

Les clés ACME servent au challenge DNS-01, à la manière de [`certbot-dns-pdns`](https://github.com/pan-net-security/certbot-dns-pdns), utilisé par Let's Encrypt et `cert-manager`. C'est un **mécanisme distinct** des PAT :

- **Limitées à une ou plusieurs zones précises**, et non à l'ensemble des droits de l'utilisateur : une clé créée pour `example.com.` ne peut pas toucher aux autres zones.
- Créées depuis la page de la zone concernée (ou réattribuées et administrées globalement depuis **Administration → Clés ACME**).
- Authentifiées par l'en-tête **`X-API-Key`**, qui ne sert nulle part ailleurs dans l'API de PowerDNS UI.

```bash
curl -H "X-API-Key: <acme-key>" https://<host>/api/acme/...
```

Chaque clé a un nom et un commentaire facultatif ; sa date de création et sa dernière utilisation sont conservées. Un administrateur peut la réattribuer à un autre utilisateur (par exemple quand un compte de service change de responsable) sans avoir à la réémettre.

Supprimer une zone, ou la donner à un autre compte, révoque ses clés ACME : créez-lui de
nouvelles clés si elle en a encore besoin.

## Laquelle utiliser

| Cas d'usage                                                                           | Identifiant                  |
| ------------------------------------------------------------------------------------- | ---------------------------- |
| Automatiser la gestion des zones et enregistrements en votre nom, ou via Swagger      | Jeton d'accès personnel      |
| Solveur DNS-01 de `cert-manager` ou `certbot`, limité à une zone                      | Clé ACME                     |
