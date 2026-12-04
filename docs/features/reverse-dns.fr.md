# DNS inverse

PowerDNS UI peut créer les [zones](zones.md) inverses (`in-addr.arpa.` pour IPv4, `ip6.arpa.` pour IPv6) directement à partir d'un réseau, sans calculer à la main le nom et les limites de la zone.

## Ce qu'il fait

- À partir d'un réseau IPv4 ou IPv6 (par exemple `192.0.2.0/24` ou `2001:db8::/64`), PowerDNS UI calcule le nom de la zone inverse qui couvre tout le réseau et la crée. Les zones inverses suivent les limites d'octet (IPv4) et de quartet (IPv6) : un préfixe entre deux limites reçoit la zone parente, par exemple `10.1.16.0/20` donne `1.10.in-addr.arpa.` ; un réseau plus petit qu'un /24 est dans la zone de son /24.
- Les enregistrements `PTR` des hôtes du réseau peuvent ensuite être générés automatiquement, ce qui évite les erreurs d'inversion d'octets ou de quartets, source fréquente de DNS inverse mal configuré.

## Pourquoi c'est important

Un DNS inverse (PTR) correct est exigé par de nombreux serveurs de messagerie dans leurs contrôles anti-spam (correspondance du HELO/EHLO ou de l'IP d'envoi avec un nom d'hôte résolvable), et c'est une bonne pratique pour tout hôte routable publiquement. Calculer à la main les limites d'une zone inverse, surtout en IPv6 ou pour un réseau IPv4 qui n'est pas un /24, est fastidieux et source d'erreurs : PowerDNS UI l'automatise.
