# Clés TSIG

Les clés [TSIG](https://doc.powerdns.com/authoritative/tsig.html) (Transaction SIGnature) authentifient les opérations DNS entre serveurs, le plus souvent les transferts de zone (AXFR/IXFR) et les requêtes DNS Update (RFC 2136), par un secret partagé plutôt que par une simple liste d'IP autorisées.

## Gestion

Depuis **Clés TSIG** (administrateurs uniquement), vous pouvez :

- lister les clés existantes ;
- créer une clé avec un nom et un algorithme (par exemple `hmac-sha256`), en fournissant votre propre secret ou en laissant PowerDNS le générer ;
- modifier le nom, l'algorithme ou le secret d'une clé ;
- supprimer une clé.

## Usages courants

- Sécuriser les transferts de zone vers un serveur secondaire : configurez la même clé TSIG sur les deux instances PowerDNS, puis référencez-la dans la requête AXFR du secondaire et dans `allow-axfr-ips` ou les métadonnées TSIG de la zone sur le primaire.
- Authentifier les notifications [autoprimary](autoprimaries.md).
- Authentifier les clients DNS Update (DNS dynamique), comme le challenge ACME DNS-01 décrit dans [Clés ACME et jetons d'accès personnels](acme-pat.md).

!!! danger "Manipulez les secrets avec précaution"
    Un secret TSIG donne à qui le détient le droit d'effectuer les opérations qu'il autorise (par exemple transférer ou modifier une zone). Traitez-le comme tout autre identifiant : changez-le avec **Modifier**, et supprimez les clés inutilisées.
