# Vigie — installation et configuration

Ce guide couvre l'installation (Unraid, Docker, Docker Compose), la configuration, les comptes, l'accès
depuis Internet, la mise à jour et le dépannage. Pour découvrir l'outil, voir la [présentation](../README.md).

- [Prérequis](#prérequis)
- [Installation sur Unraid](#installation-sur-unraid)
- [Installation avec Docker ou Docker Compose](#installation-avec-docker-ou-docker-compose)
- [Variables](#variables)
- [Premier démarrage](#premier-démarrage)
- [Comptes et droits](#comptes-et-droits)
- [Accès temporaires, journal et disponibilité](#accès-temporaires-journal-et-disponibilité)
- [Floutage des exports](#floutage-des-exports)
- [Accès depuis Internet](#accès-depuis-internet)
- [Fichiers du dossier /config](#fichiers-du-dossier-config)
- [Mise à jour et sauvegarde](#mise-à-jour-et-sauvegarde)
- [Dépannage](#dépannage)
- [Construire l'image](#construire-limage)

---

## Prérequis

- **Frigate 0.14 ou plus récent** (testé avec 0.18), avec go2rtc pour le direct (fourni avec Frigate).
- Vigie doit joindre **le port API de Frigate sans authentification** : le port `5000` (interne), et non le port
  `8971` (authentifié). C'est Vigie qui gère les connexions et les droits.
  Ce port 5000 ne doit jamais être exposé sur Internet : seul Vigie y accède, sur le réseau local.
- Docker sur une machine amd64 ou arm64 (Unraid, Synology, Raspberry Pi 4/5, serveur Linux…).
- Ressources : quelques dizaines de Mo de mémoire en temps normal. Le floutage des exports utilise le processeur
  pendant le calcul (voir plus bas). L'image fait environ 900 Mo à cause d'OpenCV et de ffmpeg.

## Installation sur Unraid

1. Copier le fichier [`unraid/my-Vigie.xml`](../unraid/my-Vigie.xml) dans
   `/boot/config/plugins/dockerMan/templates-user/`
   (partage `flash` → `config/plugins/dockerMan/templates-user`).
2. Onglet **Docker** → **Add Container** → choisir le template **Vigie**.
3. Renseigner :
   - **FRIGATE_URL** : l'adresse de Frigate, par exemple `http://192.168.0.2:5000` ;
   - **VIGIE_USER** et **VIGIE_PASSWORD** : le premier compte administrateur ;
   - le **port web** (8097 par défaut) et le dossier de configuration (`/mnt/user/appdata/vigie`).
4. **Apply**, puis ouvrir `http://<ip-du-serveur>:8097`.
5. Une fois connecté : changer le mot de passe dans **Comptes → Mon mot de passe**, puis **vider
   VIGIE_PASSWORD** dans le template (il ne sert qu'à créer le premier compte).

Les variables avancées (affichées avec « Show more settings ») : `VIGIE_TITLE`, `VIGIE_BLUR`, `TRUSTED_PROXIES`.

## Installation avec Docker ou Docker Compose

```sh
docker run -d --name vigie -p 8097:80 \
  -v /chemin/vers/vigie:/config \
  -e FRIGATE_URL=http://192.168.0.2:5000 \
  -e VIGIE_USER=admin -e VIGIE_PASSWORD=change-moi \
  --restart unless-stopped ghcr.io/bbtoff/vigie:latest
```

```yaml
services:
  vigie:
    image: ghcr.io/bbtoff/vigie:latest
    container_name: vigie
    restart: unless-stopped
    ports:
      - "8097:80"
    volumes:
      - ./vigie:/config
    environment:
      FRIGATE_URL: http://frigate:5000      # nom du service Frigate s'il est dans le même compose
      VIGIE_USER: admin
      VIGIE_PASSWORD: change-moi            # à retirer après le premier démarrage
      TZ: Europe/Paris
```

Si Frigate tourne dans le même fichier compose, `http://frigate:5000` fonctionne directement (Vigie résout les
noms d'hôte Docker).

## Variables

| Variable | Obligatoire | Rôle |
|---|---|---|
| `FRIGATE_URL` | oui | Adresse de l'API Frigate, port non authentifié : `http://192.168.0.2:5000` |
| `VIGIE_USER` / `VIGIE_PASSWORD` | non | Crée ce compte administrateur au démarrage s'il n'existe pas (le mot de passe est haché aussitôt). À vider ensuite |
| `VIGIE_TITLE` | non | Nom affiché dans le menu (défaut : Vigie) |
| `VIGIE_AUTH` | non | `off` désactive la connexion — **à n'utiliser que sur un réseau de confiance, jamais exposé** |
| `VIGIE_BLUR` | non | `off` désactive le floutage des exports |
| `TRUSTED_PROXIES` | non | Reverse proxys dont Vigie croit l'en-tête `X-Forwarded-For` (défaut : réseaux privés `10.0.0.0/8,172.16.0.0/12,192.168.0.0/16`) |
| `TZ` | non | Fuseau horaire des journaux du conteneur (l'interface utilise celui du navigateur) |

Le port interne est **80**. Le seul volume est **`/config`**.

## Premier démarrage

- Au premier lancement, Vigie crée dans `/config` une clé de session, le fichier des comptes et, si
  `VIGIE_USER` / `VIGIE_PASSWORD` sont remplis, le premier administrateur.
- Sans aucun compte, l'interface reste fermée : la page de connexion explique comment en créer un.
- Le journal du conteneur indique l'adresse de Frigate utilisée et le nombre de comptes.

## Comptes et droits

Les comptes se gèrent dans le menu **Comptes** (administrateurs) :

- **Rôle** : *Administrateur* (accès à tout, gère les comptes) ou *Utilisateur*.
- **Fonctionnalités** d'un utilisateur : Direct, Événements, Enregistrements, Explorer, voir les exports,
  créer / supprimer des exports, Système.
- **Caméras** : toutes, ou une sélection.

Les droits sont appliqués **par le serveur** : un utilisateur ne peut appeler que les fonctions de Frigate utiles à
ses fonctionnalités et à ses caméras. Il ne peut ni modifier la configuration de Frigate ni le redémarrer ; la
configuration qui lui est envoyée ne contient ni adresses de flux ni identifiants de caméras.

Sécurité des comptes :

- mots de passe hachés (PBKDF2-SHA256, 210 000 itérations, sel aléatoire) dans `/config/users.conf` ;
- session dans un cookie signé (HttpOnly, SameSite, Secure en HTTPS) : 12 h, ou 30 jours avec « Se souvenir de moi » ;
  changer le mot de passe ou supprimer le compte ferme ses sessions ;
- 10 tentatives de connexion par minute et par adresse IP ;
- les actions d'écriture (export, suppression, comptes) sont refusées si elles viennent d'un autre site.

En secours, depuis la console du conteneur (Unraid : icône du conteneur → *Console*) :

```sh
vigie-passwd admin                  # crée le compte (administrateur) ou change son mot de passe
vigie-passwd marie --role user      # crée un compte utilisateur
vigie-passwd --delete marie         # supprime le compte
vigie-passwd --list                 # liste les comptes
```

## Accès temporaires, journal et disponibilité

- **Accès temporaires** (Comptes) : un lien à envoyer, valable de 1 heure à 31 jours, limité aux fonctions Direct,
  Événements et Enregistrements et aux caméras choisies. Il ouvre Vigie sans mot de passe jusqu'à l'expiration ;
  « Retirer » le désactive aussitôt. Les liens expirés sont effacés au bout de 7 jours.
- **Journal des connexions** (Comptes) : connexions réussies et échouées, déconnexions, liens ouverts ou refusés,
  changements de comptes, avec l'adresse IP et l'appareil. Fichier `/config/journal.log`, limité à 512 Ko.
- **Disponibilité des caméras** (Système) : Vigie interroge Frigate chaque minute et garde 8 jours d'historique
  dans `/config/camera-history.json`. Une caméra est « en coupure » quand Frigate ne reçoit plus d'images.
  L'historique commence à l'installation.

## Floutage des exports

Depuis **Exports → un export → Flouter…**, l'éditeur permet de poser des zones de flou. Mode d'emploi complet,
points clés et suivi automatique : [FLOUTAGE.md](FLOUTAGE.md).

- **Calcul** : dans le conteneur, sur le processeur.
  - Rendu de zones posées à la main : environ 1 à 2 fois la durée de la vidéo en 4K, bien moins en 1080p.
  - « Proposer automatiquement » analyse 3 images par seconde : compter environ 2 secondes de calcul par seconde
    de vidéo.
- **Utilisation du processeur** : réglable dans **Système → Réglages** (administrateurs), appliqué au calcul suivant :
  - *Économe* : moitié des cœurs, passe après tout le reste (le plus lent, n'affecte pas Frigate) ;
  - *Équilibré* (par défaut) : tous les cœurs, Frigate reste prioritaire ;
  - *Maximum* : tous les cœurs, même priorité que Frigate et encodage plus rapide (le direct peut ralentir pendant le calcul).
  Si le conteneur est limité à certains cœurs (Unraid : *CPU Pinning*), seuls ceux-là sont utilisés.
- **Stockage** : vidéos floutées et montages dans `/config/floutes`. Au-delà de 50 vidéos floutées,
  les plus anciennes sont effacées. La vidéo d'origine n'est jamais modifiée.
- **Son** : retiré des vidéos floutées (les voix identifient aussi).
- **Droits** : réservé aux comptes qui peuvent créer des exports et voient toutes les caméras.
- **Désactiver** : `VIGIE_BLUR=off`.

La détection automatique n'est qu'une aide : vérifier la vidéo avant de la diffuser.

## Accès depuis Internet

Vigie peut être exposé derrière un reverse proxy HTTPS (Nginx Proxy Manager, Traefik, Caddy…). Recommandé :

1. **HTTPS obligatoire**, avec HSTS (dans Nginx Proxy Manager : *Force SSL* et *HSTS Enabled*).
2. **WebSockets activés** sur le proxy (nécessaire au direct).
3. **`TRUSTED_PROXIES`** réglé sur l'adresse du proxy, pour que Vigie (limites de connexion, journal) voie
   l'adresse réelle des visiteurs.
4. **Une authentification devant Vigie** (Authelia, Authentik…) en plus de sa propre page de connexion.
   Avec Authelia et Nginx Proxy Manager, dans l'onglet *Advanced* de l'hôte :

   ```nginx
   include /config/snippets/authelia-location.conf;
   location / {
       include /config/snippets/proxy.conf;
       include /config/snippets/authelia-authrequest.conf;
       include /config/snippets/websocket.conf;
       proxy_pass $forward_scheme://$server:$port;
   }
   ```

   (les fichiers `snippets` sont ceux de la documentation d'Authelia pour NPM).
5. **Un filtre contre les attaques par force brute** (CrowdSec, fail2ban) sur les journaux du proxy : les échecs de
   connexion sont des `POST /auth/login` en 401. Exemple de scénario CrowdSec :

   ```yaml
   type: leaky
   name: local/vigie-bf
   description: "Échecs de connexion répétés sur Vigie"
   filter: "evt.Meta.http_verb == 'POST' && evt.Meta.http_path startsWith '/auth/login' && evt.Meta.http_status == '401'"
   groupby: evt.Meta.source_ip
   capacity: 5
   leakspeed: 1m
   blackhole: 5m
   labels:
     remediation: true
   ```

   Pensez à mettre en liste blanche vos propres adresses fixes (bureau…).
6. Ne jamais exposer le port 5000 de Frigate.

## Fichiers du dossier /config

| Fichier | Contenu |
|---|---|
| `users.conf` | Comptes et empreintes des mots de passe |
| `permissions.json` | Droits des utilisateurs |
| `.session-key` | Clé de signature des sessions (la supprimer déconnecte tout le monde) |
| `guests.json` | Accès temporaires |
| `journal.log` | Journal des connexions |
| `camera-history.json` | Disponibilité des caméras |
| `floutes/` | Vidéos floutées et montages de l'éditeur |

## Mise à jour et sauvegarde

- **Unraid** : onglet Docker → *Check for updates* → *Apply update*.
- **Docker** : `docker pull ghcr.io/bbtoff/vigie:latest` puis recréer le conteneur
  (`docker compose up -d` avec Compose).
- **Sauvegarde** : le dossier `/config` suffit (comptes, droits, accès, historique, montages).
  La disposition des caméras est enregistrée dans chaque navigateur.

## Dépannage

| Symptôme | Cause probable et solution |
|---|---|
| « Frigate injoignable » / pas d'image | `FRIGATE_URL` incorrecte, ou port 8971 (authentifié) au lieu de 5000. Tester depuis le serveur : `curl http://<ip>:5000/api/version` |
| Le direct reste noir, les images fonctionnent | Flux H.265 non lu par le navigateur, ou WebSockets bloqués par le proxy. Passer en mode « Images », activer les WebSockets, ou déclarer un flux secondaire H.264 dans Frigate (`live.streams`) |
| Retour à la page de connexion après la connexion | Horloge du serveur décalée, ou cookie bloqué. En HTTPS derrière un proxy, vérifier que le proxy transmet `X-Forwarded-Proto` |
| Toutes les connexions semblent venir de la même adresse | `TRUSTED_PROXIES` ne contient pas l'adresse du reverse proxy |
| « Trop de tentatives » | 10 essais par minute et par adresse : patienter une minute |
| Un lien d'accès temporaire est refusé | Lien expiré ou retiré : en créer un nouveau dans Comptes |
| Lecture des enregistrements saccadée ou impossible | Segments sans piste audio ou très courts côté caméra : Vigie bascule seul en lecture MP4 par tranches |
| La PiP n'a pas de zoom interactif | La PiP interactive demande HTTPS et Chrome / Edge ; sinon, ses boutons ⏮ / ⏭ dézooment / zooment |
| Disponibilité des caméras vide | L'historique commence à l'installation ; il se remplit minute par minute |
| Mot de passe administrateur perdu | Console du conteneur : `vigie-passwd <nom>` |

Le journal du conteneur (`docker logs vigie`) indique les erreurs de démarrage, les échecs de connexion et l'état
du service de floutage.

## Construire l'image

```sh
docker build -t vigie:latest .
```

L'image officielle est construite et testée par GitHub Actions à chaque modification de la branche `main`
(connexion, droits, invités, journal, floutage), pour amd64 et arm64.
