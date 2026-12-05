# PowerDNS UI

**PowerDNS UI** est une interface web moderne de gestion du [serveur PowerDNS Authoritative](https://www.powerdns.com/auth.html). Elle s'appuie sur l'API REST de PowerDNS, avec un frontend Angular, un backend FastAPI et sa propre couche d'utilisateurs, de rôles et d'audit : les équipes gèrent zones, enregistrements, DNSSEC, zones catalogues et le reste sans manipuler l'API brute ni une ligne de commande.

[![License](https://img.shields.io/badge/License-MIT-blue)](license.md)
![Python](https://img.shields.io/badge/Python-3.15%2B-blue)
![Angular](https://img.shields.io/badge/Angular-22-green)

[Démarrer :material-arrow-right:](getting-started.md){ .md-button .md-button--primary }
[Voir sur GitHub :material-github:](https://github.com/cyr-ius/powerdns-ui){ .md-button }

## Pourquoi PowerDNS UI

PowerDNS fournit une API REST complète, mais aucune interface web officielle. PowerDNS UI comble ce manque avec :

- un déploiement en **un seul conteneur** : l'application Angular est servie par FastAPI ;
- **ses propres comptes, rôles et permissions**, au-dessus de la clé d'API PowerDNS : les utilisateurs n'ont jamais besoin d'un accès direct à PowerDNS ;
- un **journal d'audit** complet de chaque action, avec export syslog en option ;
- la prise en charge des fonctions avancées de PowerDNS : DNSSEC, zones catalogues, enregistrements Lua, vues et réseaux DNS (LMDB), clés TSIG, autoprimaries.

## Fonctionnalités

| Domaine                                | Points forts                                                                                                 |
| -------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| **Zones DNS**                          | Création, modification, suppression (Native / Master / Slave), gestion des enregistrements, catalogue dès la création |
| **DNSSEC**                             | Gestion des clés cryptographiques par zone                                                                   |
| **DNS inverse**                        | Création des zones PTR IPv4/IPv6 et génération automatique des enregistrements PTR                           |
| **Enregistrements Lua**                | Activation par zone des enregistrements Lua dynamiques (super admin et admin de zone uniquement)             |
| **Zones catalogues**                   | Zones productrices (membres gérés à la main) et consommatrices (synchronisation automatique par AXFR)        |
| **Clés ACME**                          | Clés d'API par zone et par utilisateur pour les challenges ACME DNS-01 (Let's Encrypt / cert-manager)        |
| **Clés TSIG**                          | Création et gestion des clés de signature                                                                    |
| **Autoprimaries**                      | Configuration automatique des serveurs primaires                                                             |
| **Vues DNS** _(LMDB uniquement)_       | Split-horizon, association zone ↔ vue                                                                        |
| **Réseaux** _(LMDB uniquement)_        | Affectation des réseaux aux vues                                                                             |
| **Recherche**                          | Recherche globale dans les zones, les enregistrements et les commentaires                                    |
| **Statistiques**                       | Métriques du serveur PowerDNS en temps réel                                                                  |
| **Configuration du serveur**           | Affichage de la configuration active                                                                         |
| **Journal d'audit**                    | Historique de toutes les actions des utilisateurs et logs PowerDNS, export vers syslog                       |
| **Gestion des utilisateurs**           | Rôles admin / manager / lecteur par compte                                                                   |
| **SSO OIDC**                           | Authentification déléguée (Keycloak, Authentik, etc.)                                                        |
| **Thème**                              | Clair / sombre / automatique, mémorisé par utilisateur                                                       |

La section [Fonctionnalités](features/zones.md) détaille chaque domaine ; pour déployer une première instance, passez directement au [démarrage rapide](getting-started.md).

## Architecture

```text
┌─────────────────────────────────────┐
│       Navigateur (Angular 22)       │
└───────────────┬─────────────────────┘
                │ HTTP
┌───────────────▼─────────────────────┐
│        FastAPI  (Python 3.15+)      │
│        SQLite  (SQLModel)           │
└───────────────┬─────────────────────┘
                │ API REST
┌───────────────▼─────────────────────┐
│   PowerDNS Authoritative Server     │
└─────────────────────────────────────┘
```

Le frontend Angular est compilé puis servi par FastAPI : un seul conteneur suffit pour un déploiement complet. PowerDNS UI n'accède jamais directement à la base de PowerDNS : chaque opération passe par l'API REST officielle de PowerDNS Authoritative, et elle est en plus autorisée, journalisée et attribuée à un utilisateur et à un compte PowerDNS UI.

## Pour aller plus loin

- [Démarrage rapide](getting-started.md) : Docker Compose en moins de cinq minutes.
- [Configuration](configuration/powerdns.md) : prérequis côté PowerDNS et variables d'environnement.
- [Fonctionnalités](features/zones.md) : zones, DNSSEC, zones catalogues, enregistrements Lua, TSIG, autoprimaries, vues et réseaux.
- [Administration](administration/roles-permissions.md) : rôles, gestion des utilisateurs, journal d'audit.
- [Référence de l'API](api.md) : l'interface Swagger intégrée et les modes d'authentification.
- [Développement](development.md) : lancer le backend et le frontend en local.
