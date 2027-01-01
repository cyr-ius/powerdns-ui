# Gestion des utilisateurs

Les administrateurs gèrent les utilisateurs et les comptes depuis **Administration → Utilisateurs** et **Administration → Comptes**.

## Utilisateurs

- **Créer** un utilisateur (nom, mot de passe, rôle) : voir [Rôles et permissions](roles-permissions.md) pour les droits de chaque rôle.
- **Modifier** le profil, le rôle ou les comptes d'un utilisateur.
- **Réinitialiser le mot de passe** : définit un nouveau mot de passe sans demander l'ancien (utile quand un utilisateur est bloqué). Cela ferme ses sessions et révoque ses jetons d'accès personnels ; un utilisateur qui change lui-même son mot de passe garde ses jetons.
- **Supprimer** un utilisateur.

### Politique de mot de passe

Un mot de passe défini depuis l'interface ou l'API (création d'utilisateur, réinitialisation, changement de mot de passe) doit compter au moins **12 caractères**, avec une minuscule, une majuscule, un chiffre et un symbole (tout caractère non alphanumérique). Les formulaires affichent chaque critère en direct, et l'API refuse un mot de passe qui ne respecte pas la politique avec `422`, après avoir inscrit la tentative au journal d'audit. Les mots de passe existants continuent de fonctionner : la politique s'applique quand un mot de passe est défini.

Le tout premier compte super administrateur est créé automatiquement au démarrage (`ADMIN_USERNAME`, `admin` par défaut), sans mot de passe. Définissez-le avec `python -m app.cli reset-password` (dans le conteneur), qui affiche un mot de passe généré ; l'utilisateur doit le changer à la connexion suivante. Voir [Démarrage rapide](../getting-started.md).

## Comptes

Les comptes sont l'unité de regroupement des zones et des utilisateurs :

- **Créer ou modifier** un compte.
- **Rattacher des utilisateurs** à un compte, chacun avec son propre rôle sur ce compte (`Admin`, `Manager`, `Viewer`).
- **Supprimer** un compte.

Un utilisateur peut appartenir à plusieurs comptes, avec éventuellement un rôle différent sur chacun : ses droits effectifs sur une zone découlent des comptes qui la possèdent, plus un éventuel rôle d'[administrateur de zone](roles-permissions.md#zone-admin-a-per-zone-role) sur cette zone précise.

## Types d'enregistrement

Les super administrateurs choisissent la liste des types d'enregistrement DNS proposés à la création d'un enregistrement, depuis **Administration → Types d'enregistrement** : par exemple pour masquer les types inutiles à votre organisation, ou pour que le type `LUA` n'apparaisse que là où les [enregistrements Lua](../features/lua-records.md) sont activés.

## OIDC

L'authentification unique OIDC se configure depuis **Administration → OIDC** : voir [Connecteurs OIDC et e-mail](../configuration/oidc-mail.md) pour le fonctionnement complet et les garanties de sécurité.
