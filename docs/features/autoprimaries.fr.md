# Autoprimaries

Les [autoprimaries](https://doc.powerdns.com/authoritative/modes-of-operation.html#autoprimary) permettent à un serveur PowerDNS secondaire d'accepter et de créer automatiquement les nouvelles zones notifiées par un primaire de confiance, sans créer chaque zone secondaire à la main.

## Fonctionnement

Une fois l'IP d'un serveur primaire (et son nom de serveur de noms, tel qu'envoyé dans le `NOTIFY`) enregistrée comme autoprimary, ce primaire peut envoyer un `NOTIFY` au secondaire pour une **nouvelle** zone qu'il ne connaît pas encore. Le secondaire la crée alors automatiquement comme zone `Slave` et la récupère par AXFR, au lieu de rejeter le `NOTIFY` faute de zone correspondante.

## Gestion

Depuis **Autoprimaries** (administrateurs uniquement), vous pouvez :

- lister les autoprimaries enregistrés ;
- ajouter un autoprimary par adresse IP et nom de serveur de noms (avec un libellé de compte facultatif) ;
- supprimer un autoprimary.

C'est surtout utile pour les parcs importants ou changeants, où des zones sont souvent ajoutées sur le primaire et où créer chaque zone `Slave` à la main sur chaque secondaire ne passerait pas à l'échelle.
