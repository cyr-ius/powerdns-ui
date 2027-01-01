# Enregistrements Lua

Les [enregistrements Lua](https://doc.powerdns.com/authoritative/lua-records/index.html) produisent des réponses DNS dynamiques à l'aide de petits scripts Lua intégrés aux enregistrements de la zone : réponses selon la géographie, bascule selon l'état de santé, round robin pondéré, ou réponses qui dépendent de l'IP du résolveur.

## Activer les enregistrements Lua sur une zone

L'activation se fait **par zone**. Seul un **super administrateur** peut activer les enregistrements Lua et écrire des enregistrements `LUA` (voir [Rôles et permissions](../administration/roles-permissions.md)) ; les autres rôles peuvent seulement les supprimer :

1. Ouvrez une zone → onglet **Paramètres**.
2. Activez l'option **Enregistrements Lua**.
3. Le type `LUA` est ajouté automatiquement aux types d'enregistrement disponibles de la zone, et les super administrateurs l'utilisent ensuite comme n'importe quel autre type.

!!! danger "Les enregistrements Lua exécutent du code sur le serveur DNS"
    PowerDNS n'isole pas le code d'un enregistrement Lua : la personne qui en écrit un peut exécuter des commandes sur le serveur PowerDNS. C'est pourquoi ils sont réservés aux super administrateurs, tout comme les types génériques `TYPEnnn`, que PowerDNS peut lire comme `LUA`.

    PowerDNS UI ne contrôle pas ce que PowerDNS reçoit par d'autres voies. Quand les deux options ci-dessous sont activées, une zone transférée depuis un primaire (zone Secondary) ou une mise à jour DNS Update peut aussi apporter des enregistrements Lua : n'utilisez que des primaires et des sources de mise à jour de confiance. Si vous n'utilisez pas les enregistrements Lua, laissez ces deux options désactivées.

## Prérequis côté serveur

Les enregistrements Lua doivent aussi être activés au niveau du serveur PowerDNS :

```ini
enable-lua-records=yes
```

!!! warning "PowerDNS ≥ 5.1"
    Depuis PowerDNS 5.1, modifier des enregistrements `LUA` par l'API, AXFR/IXFR ou DNS Update exige en plus :

    ```ini
    enable-lua-record-updates=yes
    ```

    Sans lui, la **résolution** des enregistrements Lua existants continue de fonctionner, mais les **écritures** (y compris depuis PowerDNS UI) sont refusées par l'API de PowerDNS.

Voir [Configuration de PowerDNS](../configuration/powerdns.md#lua-records) pour la configuration complète du serveur.
