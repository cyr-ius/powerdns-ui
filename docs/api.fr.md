# Référence de l'API

Le backend de PowerDNS UI est une application FastAPI, et la documentation interactive de l'API est générée automatiquement par l'instance en cours d'exécution : ce site ne recopie pas la référence des routes, il y renvoie.

## Interface Swagger

- **http://localhost:8080/api/docs**

Le schéma OpenAPI déclare le schéma Bearer des [jetons d'accès personnels](features/acme-pat.md#personal-access-tokens-pat) : vous pouvez donc autoriser les requêtes « Try it out » de Swagger avec un jeton créé depuis votre profil.

L'interface Swagger et le schéma OpenAPI ne sont exposés que si [`SWAGGER_ENABLED=true`](configuration/environment-variables.md) ; laissez-les désactivés en production si vous ne voulez pas documenter publiquement la surface de l'API.

## Schémas d'authentification

| Schéma                  | En-tête                                              | Portée                                     | Détails                                                       |
| ----------------------- | ---------------------------------------------------- | ------------------------------------------ | ------------------------------------------------------------- |
| Jeton d'accès personnel | `Authorization: Bearer <token>`                      | Mêmes droits que l'utilisateur qui l'a créé | [Clés ACME et jetons d'accès personnels](features/acme-pat.md) |
| Clé ACME                | `X-API-Key: <key>`                                   | Limitée à des zones précises               | [Clés ACME et jetons d'accès personnels](features/acme-pat.md) |
| Cookie de session       | Posé par `/api/auth/login` (ou le retour OIDC)       | Mêmes droits que l'utilisateur connecté    | Utilisé par l'interface web elle-même                         |

## Sonde de santé

`GET /api/health` est exempté de la [limitation de débit](configuration/rate-limiting.md) et ne demande aucune authentification : utilisez-le pour les sondes liveness et readiness des conteneurs.

## Pagination

Les listes relayées depuis PowerDNS acceptent trois paramètres de requête facultatifs :

| Paramètre | Défaut     | Description                                                             |
| --------- | ---------- | ----------------------------------------------------------------------- |
| `offset`  | `0`        | Nombre d'éléments à sauter                                              |
| `limit`   | _(tous)_   | Taille de page, de 1 à 1000 ; sans lui, tous les éléments sont renvoyés |
| `q`       | _(aucun)_  | Garde les éléments dont le nom contient ce texte (casse ignorée)        |

Les éléments sont triés par nom, et l'en-tête de réponse `X-Total-Count` donne le nombre d'éléments qui correspondent à `q`, toutes pages comprises. Pour un utilisateur qui n'est pas super administrateur, il ne compte que les éléments qu'il peut voir.

Listes paginées : `/api/zones`, `/api/catalogues`, `/api/catalogues/{zone_id}/members`, `/api/catalogues/consumers`, `/api/catalogues/consumers/{zone_id}/members`, `/api/tsigkeys`, `/api/autoprimaries`, `/api/networks`, `/api/views` et `/api/views/{view}`.

```bash
curl -s -D - -H "Authorization: Bearer $TOKEN" \
  "https://dns.example.com/api/zones?offset=50&limit=50&q=example"
```
