# Zones catalogues

Les [zones catalogues](https://doc.powerdns.com/authoritative/catalog.html) ([RFC 9432](https://www.rfc-editor.org/rfc/rfc9432)) permettent à un serveur PowerDNS de distribuer automatiquement la création des zones aux serveurs secondaires, sans configurer chaque zone sur chaque secondaire.

## Producer

Une zone catalogue **Producer** est une zone primaire qui liste des zones membres. Quand une zone est ajoutée à un Producer, les serveurs secondaires Consumer la découvrent et la créent automatiquement au transfert de zone suivant.

- Créez un Producer depuis l'onglet **Catalogues → Producer**.
- Rattachez une zone existante à un Producer soit [à la création de la zone](zones.md#creating-a-zone), soit depuis la page Catalogues.
- Ajoutez ou retirez des zones membres à la main depuis la liste des membres du Producer.

## Consumer

Une zone catalogue **Consumer** est une zone secondaire qui reçoit sa configuration d'un Producer par AXFR. Les zones membres sont créées automatiquement par PowerDNS après chaque transfert de zone : elles **ne peuvent pas** être gérées à la main côté Consumer.

- Créez un Consumer depuis l'onglet **Catalogues → Consumer**. Seul un **super administrateur** peut en créer ou en modifier un : son Producer décide des zones que PowerDNS crée, quels que soient leur nom et leur compte.
- Indiquez le nom du catalogue (identique au nom de la zone du Producer) et la ou les adresses IP du serveur Producer.
- Les zones membres reçues s'affichent en **lecture seule** : elles reflètent ce que PowerDNS a réellement créé lors du dernier transfert.

## Architecture type

```text
Producer (primaire, par exemple "catalog.example.com.")
  └── zones membres : example.com., example.net., ...
        │  AXFR
        ▼
Consumer (secondaire)
  └── reçoit et crée automatiquement les mêmes zones membres
```

C'est le remplacement recommandé de l'approche classique `also-notify` ou `slave-config` recopiée à la main quand de nombreuses zones tournent sur plusieurs secondaires : ajoutez ou retirez une zone une seule fois sur le Producer, et chaque Consumer suit automatiquement.
