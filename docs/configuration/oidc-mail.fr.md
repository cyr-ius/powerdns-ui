# Connecteurs OIDC et e-mail

## Authentification unique OIDC

L'authentification unique (Keycloak, Authentik, et tout fournisseur compatible OpenID Connect) se configure entièrement depuis l'interface web : **Administration → OIDC**. Aucune variable d'environnement n'est nécessaire : les réglages sont enregistrés en base, et peuvent être remplacés ou figés par les [variables d'environnement](environment-variables.md#oidc-mail-connectors) décrites plus haut.

Champs configurables : activation, Client ID, Client Secret, URL de découverte, URL de retour, scopes, désactivation de la connexion locale, déconnexion initiée par l'application. La liste complète des variables qui peuvent les remplacer est dans [Variables d'environnement](environment-variables.md#oidc-mail-connectors).

Les deux secrets sont chiffrés dans la base, avec une clé dérivée de `SECRET_KEY` :

- Cela protège une copie de la base seule. Avec SQLite et une clé générée, la base et la clé sont toutes deux dans `DATA_DIR` : définissez `SECRET_KEY` dans l'environnement pour les séparer.
- **Changer `SECRET_KEY` les rend illisibles** : les connecteurs s'arrêtent jusqu'à ce que vous saisissiez de nouveau les secrets. Si la connexion locale est désactivée, plus personne ne peut se connecter : définissez `OIDC_CLIENT_SECRET`, ou `OIDC_ONLY=false`, dans l'environnement, puis redémarrez.
- Revenir à une ancienne version oblige aussi à les saisir de nouveau. Les sauvegardes antérieures au chiffrement les contiennent encore en clair : renouvelez les secrets après la mise à jour.
- Quand la clé générée ne peut pas être écrite dans `DATA_DIR`, les secrets restent en clair, car ils seraient perdus au redémarrage.

Le Client Secret et le mot de passe SMTP sont en écriture seule : une fois enregistrés, ils ne sont jamais renvoyés au navigateur. Laissez le champ vide pour garder la valeur enregistrée, ou saisissez-en une nouvelle pour la remplacer. La valeur enregistrée n'est conservée que pour la même destination : changer le Client ID ou l'URL de découverte (OIDC), ou l'hôte, le port ou l'utilisateur (SMTP), oblige à saisir de nouveau le secret, pour qu'il ne parte jamais vers un autre serveur.

### Garanties de sécurité

- **`OIDC_ONLY`** (ancien `OIDC_LOCAL_LOGIN_DISABLED`) n'est appliqué que s'il existe au moins un **administrateur OIDC actif** : l'application refuse tout changement qui empêcherait tout le monde d'accéder à l'interface.
- Une identité OIDC ne peut **jamais prendre la place d'un compte local existant** : les comptes sont associés explicitement, jamais fusionnés en silence d'après l'e-mail ou le nom d'utilisateur.
- L'`issuer` du document de découverte doit être l'**issuer configuré** (l'URL de découverte sans `/.well-known/openid-configuration`), à une barre oblique finale près. Sinon la connexion SSO est refusée, et le log du serveur donne l'issuer annoncé. Utilisez l'adresse publique du fournisseur, pas une adresse interne (`http://keycloak:8080/…`).
- **`OIDC_LOGOUT_ENABLED`** exige que le fournisseur annonce un `end_session_endpoint` dans son document de découverte. L'`id_token` reçu à la connexion est conservé dans un cookie HttpOnly et renvoyé comme `id_token_hint` à la déconnexion. `OIDC_POST_LOGOUT_REDIRECT_URI` doit être enregistrée chez le fournisseur comme URL de redirection autorisée après déconnexion.

## Connecteur e-mail (SMTP) {#mail-smtp-connector}

Il se configure dans **Administration → Mail** et sert à envoyer par e-mail des alertes d'audit (échecs de connexion, suppressions, etc., à filtrer avec `SMTP_ALERT_*`).

L'écran des paramètres e-mail propose un bouton **Envoyer un e-mail de test**. Il essaie le relais avec les réglages affichés à l'écran, sans les enregistrer : pratique pour valider les identifiants et le mode TLS avant d'appliquer une modification.

Choisissez une seule de ces options :

- `SMTP_SECURITY=tls` (ou `SMTP_USE_TLS=true`) pour le TLS implicite (SMTPS, en général port 465) ;
- `SMTP_SECURITY=starttls` (ou `SMTP_USE_STARTTLS=true`) pour passer en STARTTLS sur une connexion en clair (en général port 587, le défaut) ;
- `SMTP_SECURITY=none` pour un relais en clair.

Avec `tls` et `starttls`, le certificat du relais doit être valide pour `SMTP_HOST` : un certificat auto-signé ou expiré est refusé. Si le certificat du relais vient d'une autorité privée, montez un fichier PEM qui contient cette autorité **et** les autorités publiques, et donnez son chemin à la variable `SSL_CERT_FILE` du conteneur : elle remplace les autorités par défaut pour toutes les connexions TLS sortantes.
