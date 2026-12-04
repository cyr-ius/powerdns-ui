# DNSSEC

DNSSEC se gère par [zone](zones.md), depuis l'onglet **DNSSEC** de la zone.

## Ce que vous pouvez faire

- Activer ou désactiver la signature DNSSEC de la zone.
- Gérer les clés cryptographiques (KSK/ZSK) : les créer avec le type, l'algorithme et la taille de votre choix, ou laisser PowerDNS choisir des valeurs par défaut raisonnables.
- **Activer ou désactiver** une clé : elle sert, ou non, à signer la zone.
- **Publier ou retirer** une clé : son enregistrement `DNSKEY` est présent, ou non, dans la zone, indépendamment de son activité de signature.
- Afficher les enregistrements `DNSKEY`, `DS` et `CDS` à transmettre à la zone parente ou au registrar.

## Cycle de vie des clés

| État          | Signification                                                                    |
| ------------- | -------------------------------------------------------------------------------- |
| `active`      | La clé signe les enregistrements de la zone                                      |
| `inactive`    | La clé existe mais ne signe pas actuellement                                     |
| `published`   | L'enregistrement `DNSKEY` de la clé est servi dans la zone                       |
| `unpublished` | L'enregistrement `DNSKEY` de la clé est retenu (par exemple pendant un roulement) |

Cela correspond directement à l'API `cryptokeys` de PowerDNS, qui permet de basculer `active` et `published` indépendamment : c'est la condition d'un roulement de clés sûr (publier une nouvelle clé avant de l'activer, garder l'ancienne publiée pendant un TTL après sa désactivation, etc.).

## Transmission au registrar

Une fois DNSSEC activé et les clés publiées, recopiez le ou les enregistrements `DS` (ou `CDS`, si votre registrar gère la détection automatique CDS/CDNSKEY) affichés dans l'onglet DNSSEC dans le champ DS de votre registrar, pour compléter la chaîne de confiance depuis la zone parente.
