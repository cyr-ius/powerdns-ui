# Rôles et permissions

Les utilisateurs sont regroupés en **comptes**. Chaque compte est associé à des zones et à des utilisateurs, qui ont chacun un rôle sur ce compte.

| Rôle                         | Zones           | Enregistrements      | Membres              | Paramètres de zone (types d'enregistrement)      |
| ---------------------------- | --------------- | -------------------- | -------------------- | ------------------------------------------------ |
| **Super administrateur**     | Toutes          | Lecture et écriture  | Gestion complète     | :material-check: Toutes les zones                |
| **Administrateur de compte** | Son compte      | Lecture et écriture  | Gestion du compte    | —                                                |
| **Gestionnaire**             | Son compte      | Lecture et écriture  | —                    | —                                                |
| **Lecteur**                  | Son compte      | Lecture seule        | —                    | —                                                |
| **Administrateur de zone**   | Sa zone         | Lecture et écriture  | Gestion de la zone   | :material-check: Sa zone                         |

## Rôles au niveau du compte

- **Super administrateur** (Super Admin) : administrateur global, avec un accès sans restriction à toutes les zones, tous les comptes et tous les écrans d'administration, dont la [gestion des utilisateurs](user-management.md), la [configuration OIDC et e-mail](../configuration/oidc-mail.md) et le [journal d'audit](audit-log.md).
- **Administrateur de compte** (Account Admin) : lecture et écriture sur les zones du compte ; il choisit aussi quels utilisateurs appartiennent au compte, et avec quel rôle.
- **Gestionnaire** (Manager) : lecture et écriture sur les zones du compte, sans droit de gestion des utilisateurs.
- **Lecteur** (Viewer) : accès en lecture seule aux zones du compte.

## Administrateur de zone : un rôle par zone {#zone-admin-a-per-zone-role}

Le rôle **Administrateur de zone** (Zone Admin) s'attribue depuis l'onglet **Membres** d'une zone, indépendamment du rôle de la personne sur le compte. Il donne le contrôle complet des paramètres de cette zone, dont :

- le choix des types d'enregistrement disponibles dans la zone, sauf `LUA` ;
- la gestion des membres de la zone (qui d'autre y a accès).

Un administrateur de compte peut ainsi déléguer finement une seule zone (par exemple à une équipe qui ne possède qu'un sous-domaine) sans lui donner les droits de gestionnaire ou d'administrateur sur tout le compte.

## Portée des permissions

La plupart des routes de lecture (zones, catalogues, recherche) limitent les résultats aux comptes de l'utilisateur, sauf pour un super administrateur, qui n'a aucun filtre. La gestion des vues et réseaux, des clés TSIG, des autoprimaries, des [enregistrements Lua](../features/lua-records.md) et des [catalogues Consumer](../features/catalog-zones.md#consumer) est réservée aux super administrateurs, car elle touche le serveur entier ou plusieurs zones, et pas seulement les zones d'un compte.
