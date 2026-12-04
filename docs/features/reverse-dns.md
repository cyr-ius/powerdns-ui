# Reverse DNS

PowerDNS UI can create reverse (`in-addr.arpa.` for IPv4, `ip6.arpa.` for IPv6) [zones](zones.md) directly from a network, instead of requiring the zone name and boundary to be computed by hand.

## What it does

- Given an IPv4 or IPv6 network (e.g. `192.0.2.0/24` or `2001:db8::/64`), PowerDNS UI computes the name of the reverse zone that covers the whole network and creates it. Reverse zones follow octet (IPv4) and nibble (IPv6) boundaries: a prefix between two boundaries gets the parent zone, e.g. `10.1.16.0/20` gives `1.10.in-addr.arpa.`; a network smaller than a /24 lives in the zone of its /24.
- `PTR` records can then be generated automatically for hosts in the network, avoiding manual octet/nibble reversal errors that are a common source of misconfigured reverse DNS.

## Why it matters

Correct reverse DNS (PTR) is required by many mail servers as part of anti-spam checks (matching HELO/EHLO or the sending IP to a resolvable hostname), and is generally good practice for any publicly routable host. Computing reverse zone boundaries by hand — especially for IPv6 or for IPv4 networks not on a /24 boundary — is tedious and error-prone; PowerDNS UI automates it.
