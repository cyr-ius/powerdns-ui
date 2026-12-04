# Zones et enregistrements DNS

PowerDNS UI couvre tout le cycle de vie des zones, au-dessus de l'API de PowerDNS Authoritative.

## Types de zone

Une zone peut être créée selon l'un des trois types de PowerDNS :

- **Native** : zone autonome, sans réplication gérée par PowerDNS lui-même (typique d'un serveur faisant autorité unique, ou d'une réplication faite hors de PowerDNS, par exemple au niveau de la base).
- **Master** : zone primaire ; les modifications sont servies aux secondaires configurés par notifications et AXFR/IXFR.
- **Slave** : zone secondaire ; le contenu est récupéré depuis un ou plusieurs `masters` par AXFR et tenu à jour automatiquement.

Chaque zone appartient à un **compte** et peut, à sa création, être rattachée à un [catalogue](catalog-zones.md) : le compte détermine qui peut gérer la zone, le catalogue la façon dont elle est distribuée par AXFR.

## Créer une zone {#creating-a-zone}

Depuis **Zones → Nouvelle zone**, indiquez :

- le nom (FQDN) ;
- le type (`Native`, `Master` ou `Slave`) ;
- les serveurs de noms (qui créent les enregistrements `NS` initiaux) ;
- les masters (adresses IP, pour les zones `Slave` uniquement) ;
- le compte (compte propriétaire, qui détermine visibilité et droits) ;
- le catalogue (facultatif, rattache la zone comme membre d'un catalogue Producer) ;
- le comportement SOA-EDIT-API.

## Enregistrements

Les enregistrements d'une zone sont regroupés en RRsets par nom et type, et permettent :

- d'ajouter, modifier et supprimer des enregistrements dans un RRset (plusieurs enregistrements par nom et type, par exemple des `A` en round robin) ;
- un `content` et un indicateur `disabled` par enregistrement : un enregistrement désactivé reste dans la zone sans être servi ;
- un `TTL` par RRset ;
- des **commentaires** sur les RRsets, avec le compte de l'auteur et la date de modification : pratique pour suivre les changements indépendamment du [journal d'audit](../administration/audit-log.md).

Les types d'enregistrement disponibles peuvent être restreints par zone depuis l'onglet **Paramètres** de la zone (voir [Enregistrements Lua](lua-records.md) pour l'ajout du type `LUA`).

## Pour aller plus loin

- [DNSSEC](dnssec.md) : clés de signature, KSK/ZSK, enregistrements DS/CDS
- [DNS inverse](reverse-dns.md) : création de zones PTR à partir d'un réseau IPv4 ou IPv6
- [Zones catalogues](catalog-zones.md) : appartenance Producer/Consumer
- [Enregistrements Lua](lua-records.md) : réponses dynamiques
