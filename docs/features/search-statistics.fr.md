# Recherche et statistiques

## Recherche

La page **Recherche** interroge la route `/search-data` de PowerDNS sur :

- les noms de zone ;
- les noms et contenus des enregistrements ;
- les commentaires.

Les résultats sont limités aux zones auxquelles les comptes de l'utilisateur donnent accès (voir [Rôles et permissions](../administration/roles-permissions.md)), sauf pour les super administrateurs, qui cherchent dans toutes les zones.

## Statistiques

La page **Statistiques** affiche les métriques temps réel du serveur PowerDNS (requêtes par seconde, taux de succès des caches, compteurs de paquets, latence, etc.) telles que renvoyées par la route `/statistics`, sans interroger directement l'API de PowerDNS ni un outil de supervision séparé.

## Configuration du serveur

La page **Configuration du serveur** affiche la configuration active de PowerDNS, telle que le serveur la renvoie lui-même (`/config`) : pratique pour vérifier quels réglages (backend, valeurs DNSSEC par défaut, options de l'API, …) sont réellement appliqués, par rapport au contenu de `pdns.conf` sur le disque.

## Vidage du cache

Les super administrateurs, ainsi que les administrateurs du compte d'une zone pour cette zone, peuvent vider le cache d'un domaine depuis les outils du serveur : les enregistrements en cache sont invalidés, et les requêtes suivantes reflètent aussitôt les dernières modifications de la zone, sans attendre l'expiration des TTL.
