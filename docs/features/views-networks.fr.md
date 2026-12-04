# Vues et réseaux DNS

Les vues DNS mettent en œuvre le **DNS split-horizon** : une même requête peut recevoir des réponses différentes selon le réseau du client (par exemple des IP privées pour les clients internes et des IP publiques pour les clients externes). C'est une fonction de PowerDNS **réservée au backend LMDB**.

!!! note "Disponibilité"
    Les menus **Vues** et **Réseaux** n'apparaissent dans PowerDNS UI que si le backend PowerDNS détecté est `lmdb`. Voir [Configuration de PowerDNS](../configuration/powerdns.md#dns-views-and-networks-lmdb-backend-only) pour l'activer côté serveur.

## Vues

Une vue est un groupe nommé de variantes de zones. Depuis **Vues**, un administrateur peut :

- lister les vues existantes (telles que renvoyées par l'API `/views` de PowerDNS) ;
- associer une zone à une vue : un même nom de zone peut avoir un contenu différent par vue ;
- retirer une zone d'une vue.

## Réseaux

Un réseau (un bloc CIDR) est rattaché à une vue : PowerDNS sait ainsi quelle vue servir aux clients dont l'adresse source appartient à ce bloc. Depuis **Réseaux**, un administrateur peut :

- lister les associations réseau → vue configurées ;
- rattacher un réseau (CIDR) à une vue ;
- supprimer une association.

## Accès

La gestion des vues et des réseaux est réservée aux administrateurs.
