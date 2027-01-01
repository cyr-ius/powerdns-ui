# Journal d'audit

Chaque action faite par PowerDNS UI est tracée (connexions, modifications de zones et d'enregistrements, gestion des utilisateurs et des comptes, changements de configuration des connecteurs) dans un journal d'audit en ajout seul, accessible aux super administrateurs depuis **Administration → Journal d'audit**.

## Ce qui est enregistré

Chaque entrée contient :

| Champ                  | Description                                                                        |
| ---------------------- | ---------------------------------------------------------------------------------- |
| `username` / `user_id` | Qui a effectué l'action                                                            |
| `action`               | Ce qui a été fait, par exemple `create`, `update`, `delete`, `login`, `reassign_owner` |
| `resource_type`        | Le type d'objet concerné, par exemple `zone`, `acme_key`, `user`                   |
| `resource_id`          | L'identifiant de l'objet concerné                                                  |
| `details`              | Contexte supplémentaire (par exemple anciennes et nouvelles valeurs)               |
| `ip_address`           | IP source de la requête                                                            |
| `status`               | `success` ou `failure`                                                             |
| `created_at`           | Horodatage                                                                         |

Le journal se filtre par utilisateur, action, type de ressource, statut et période.

## Logs PowerDNS {#pdns-logs}

La page Journal d'audit affiche aussi les entrées utiles des logs du serveur PowerDNS à côté du journal propre à PowerDNS UI : un seul endroit pour rapprocher une action d'un utilisateur de ce que PowerDNS a fait en conséquence.

Ces entrées sont lues dans le tampon circulaire `logmessages` de PowerDNS (statistiques de l'API avec `?includerings=true`) et découpées comme des logs structurés : l'horodatage, le niveau, le sous-système et le message s'affichent dans des champs séparés, avec un badge coloré selon le niveau (Error/Warning/Notice/Debug/Info).

Pour que ce découpage fonctionne, le serveur PowerDNS Authoritative doit être configuré avec :

```
logging-structured=yes
loglevel=6
loglevel-show=yes
```

- `logging-structured=yes` fait produire à PowerDNS des lignes structurées `key="value"` au lieu de texte libre.
- `loglevel=6` (ou plus) donne un niveau de détail utile : en dessous, la plupart des entrées `Info` et `Notice` sont omises.
- `loglevel-show=yes` ajoute le champ `prio` (niveau) à chaque ligne, qui sert ici à colorer les entrées selon leur gravité.

Voir la [documentation des réglages de PowerDNS](https://doc.powerdns.com/authoritative/settings.html#logging-facility) pour le détail. Sans `logging-structured=yes`, les lignes s'affichent quand même, mais en texte brut, non découpé.

## Export syslog

Depuis la page Journal d'audit (bouton **Syslog : actif/inactif**), les événements d'audit peuvent être transmis à un serveur syslog externe :

- hôte et port ;
- protocole : UDP ou TCP ;
- facility syslog ;
- nom d'application.

C'est la méthode recommandée pour conserver l'historique d'audit au-delà de la base locale et l'envoyer vers un SIEM ou une chaîne de collecte de logs centrale.

## Alertes par e-mail

Indépendamment de l'export syslog, le [connecteur e-mail](../configuration/oidc-mail.md#mail-smtp-connector) peut envoyer des notifications pour une partie filtrée des événements d'audit (par action, type de ressource ou statut), réglée par `SMTP_ALERT_ACTIONS`, `SMTP_ALERT_RESOURCES` et `SMTP_ALERT_STATUSES`, ou depuis **Administration → Mail**.

Les messages syslog et les e-mails partent en arrière-plan : un serveur lent ne ralentit pas les utilisateurs. Si plus de 1 000 événements attendent l'un d'eux, les suivants ne sont pas envoyés et un avertissement est écrit dans les logs ; le journal d'audit, lui, garde toujours tous les événements.
