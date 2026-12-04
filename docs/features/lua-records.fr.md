# Enregistrements Lua

Les [enregistrements Lua](https://doc.powerdns.com/authoritative/lua-records/index.html) produisent des réponses DNS dynamiques à l'aide de petits scripts Lua intégrés aux enregistrements de la zone : réponses selon la géographie, bascule selon l'état de santé, round robin pondéré, ou réponses qui dépendent de l'IP du résolveur.

## Activer les enregistrements Lua sur une zone

L'activation se fait **par zone** et est réservée aux **super administrateurs** et aux **administrateurs de zone** (voir [Rôles et permissions](../administration/roles-permissions.md)) :

1. Ouvrez une zone → onglet **Paramètres**.
2. Activez l'option **Enregistrements Lua**.
3. Le type `LUA` est ajouté automatiquement aux types d'enregistrement disponibles de la zone, et s'utilise ensuite comme n'importe quel autre type.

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
