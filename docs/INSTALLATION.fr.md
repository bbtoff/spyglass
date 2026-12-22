# Spyglass for Frigate — installation et configuration

Ce guide couvre l'installation (Unraid, Docker, Docker Compose), la configuration, les comptes, l'accès
depuis Internet, la mise à jour et le dépannage. Pour découvrir l'outil, voir la [présentation](../README.fr.md). *[English](INSTALLATION.md)*

- [Prérequis](#prérequis)
- [Installation sur Unraid](#installation-sur-unraid)
- [Installation avec Docker ou Docker Compose](#installation-avec-docker-ou-docker-compose)
- [Variables](#variables)
- [Premier démarrage](#premier-démarrage)
- [Comptes et droits](#comptes-et-droits)
- [Accès temporaires, journal et disponibilité](#accès-temporaires-journal-et-disponibilité)
- [Floutage des exports](#floutage-des-exports)
- [Notifications sur le téléphone](#notifications-sur-le-téléphone)
- [Maison : absent / présent (Home Assistant)](#maison--absent--présent-home-assistant)
- [Écran au mur : lien kiosque](#écran-au-mur--lien-kiosque)
- [Recherche par description](#recherche-par-description)
- [Caméras motorisées, son et interphone](#caméras-motorisées-son-et-interphone)
- [Passer de Vigie à Spyglass](#passer-de-vigie-à-spyglass)
- [Accès depuis Internet](#accès-depuis-internet)
- [Fichiers du dossier /config](#fichiers-du-dossier-config)
- [Mise à jour et sauvegarde](#mise-à-jour-et-sauvegarde)
- [Dépannage](#dépannage)
- [Construire l'image](#construire-limage)

---

## Prérequis

- **Frigate 0.14 ou plus récent** (testé avec 0.18), avec go2rtc pour le direct (fourni avec Frigate).
- Spyglass doit joindre **le port API de Frigate sans authentification** : le port `5000` (interne), et non le port
  `8971` (authentifié). C'est Spyglass qui gère les connexions et les droits.
  Ce port 5000 ne doit jamais être exposé sur Internet : seul Spyglass y accède, sur le réseau local.
- Docker sur une machine amd64 ou arm64 (Unraid, Synology, Raspberry Pi 4/5, serveur Linux…).
- Ressources : quelques dizaines de Mo de mémoire en temps normal. Le floutage des exports utilise le processeur
  pendant le calcul (voir plus bas). L'image fait environ 900 Mo à cause d'OpenCV et de ffmpeg.

## Installation sur Unraid

**Le plus simple** : onglet **Apps**, chercher « Spyglass », **Install**, puis reprendre à l'étape 3.
Pour une installation à la main :

1. Copier le fichier [`templates/spyglass.xml`](../templates/spyglass.xml) dans
   `/boot/config/plugins/dockerMan/templates-user/`
   (partage `flash` → `config/plugins/dockerMan/templates-user`).
2. Onglet **Docker** → **Add Container** → choisir le template **Spyglass**.
3. Renseigner :
   - **FRIGATE_URL** : l'adresse de Frigate, par exemple `http://192.168.0.2:5000` ;
   - **SPYGLASS_USER** et **SPYGLASS_PASSWORD** : le premier compte administrateur ;
   - le **port web** (8097 par défaut) et le dossier de configuration (`/mnt/user/appdata/spyglass`).
4. **Apply**, puis ouvrir `http://<ip-du-serveur>:8097`.
5. Une fois connecté : changer le mot de passe dans **Comptes → Mon mot de passe**, puis **vider
   SPYGLASS_PASSWORD** dans le template (il ne sert qu'à créer le premier compte).

Les variables avancées (affichées avec « Show more settings ») : `SPYGLASS_TITLE`, `SPYGLASS_BLUR`, `TRUSTED_PROXIES`.

## Installation avec Docker ou Docker Compose

```sh
docker run -d --name spyglass -p 8097:80 \
  -v /chemin/vers/spyglass:/config \
  -e FRIGATE_URL=http://192.168.0.2:5000 \
  -e SPYGLASS_USER=admin -e SPYGLASS_PASSWORD=change-moi \
  --restart unless-stopped ghcr.io/bbtoff/spyglass:latest
```

```yaml
services:
  spyglass:
    image: ghcr.io/bbtoff/spyglass:latest
    container_name: spyglass
    restart: unless-stopped
    ports:
      - "8097:80"
    volumes:
      - ./spyglass:/config
    environment:
      FRIGATE_URL: http://frigate:5000      # nom du service Frigate s'il est dans le même compose
      SPYGLASS_USER: admin
      SPYGLASS_PASSWORD: change-moi            # à retirer après le premier démarrage
      TZ: Europe/Paris
```

Si Frigate tourne dans le même fichier compose, `http://frigate:5000` fonctionne directement (Spyglass résout les
noms d'hôte Docker, y compris ceux ajoutés avec `--add-host`).

## Variables

| Variable | Obligatoire | Rôle |
|---|---|---|
| `FRIGATE_URL` | oui | Adresse de l'API Frigate, port non authentifié : `http://192.168.0.2:5000` |
| `SPYGLASS_USER` / `SPYGLASS_PASSWORD` | non | Crée ce compte administrateur au démarrage s'il n'existe pas (le mot de passe est haché aussitôt). À vider ensuite |
| `SPYGLASS_TITLE` | non | Nom affiché dans le menu (défaut : Spyglass) |
| `SPYGLASS_AUTH` | non | `off` désactive la connexion — **à n'utiliser que sur un réseau de confiance, jamais exposé** |
| `SPYGLASS_LANG` | non | Langue de l'interface : `auto` (celle du navigateur, par défaut), `fr` ou `en`. Le bouton FR / EN du menu l'emporte |
| `SPYGLASS_BLUR` | non | `off` désactive le floutage des exports |
| `TRUSTED_PROXIES` | non | Reverse proxys dont Spyglass croit l'en-tête `X-Forwarded-For` (défaut : réseaux privés `10.0.0.0/8,172.16.0.0/12,192.168.0.0/16`) |
| `TZ` | non | Fuseau horaire du conteneur : heures des notifications et du résumé du matin (l'interface utilise celui du navigateur) |
| `SPYGLASS_PUSH_CONTACT` | non | Contact transmis aux services de notification (`mailto:…` ou `https://…`) ; défaut : une adresse d'exemple |

Les anciens noms (`VIGIE_USER`, `VIGIE_PASSWORD`, `VIGIE_TITLE`, `VIGIE_AUTH`, `VIGIE_BLUR`) restent acceptés.

Le port interne est **80**. Le seul volume est **`/config`**.

## Premier démarrage

- Au premier lancement, Spyglass crée dans `/config` une clé de session, le fichier des comptes et, si
  `SPYGLASS_USER` / `SPYGLASS_PASSWORD` sont remplis, le premier administrateur.
- Sans aucun compte, l'interface reste fermée : la page de connexion explique comment en créer un.
- Le journal du conteneur indique l'adresse de Frigate utilisée et le nombre de comptes.

## Comptes et droits

Les comptes se gèrent dans le menu **Comptes** (administrateurs) :

- **Rôle** : *Administrateur* (accès à tout, gère les comptes) ou *Utilisateur*.
- **Fonctionnalités** d'un utilisateur : Direct, Événements, Enregistrements, Explorer, voir les exports,
  créer / supprimer des exports, Système, piloter les caméras (orientation des caméras motorisées, interphone).
- **Caméras** : toutes, ou une sélection.

Les droits sont appliqués **par le serveur** : un utilisateur ne peut appeler que les fonctions de Frigate utiles à
ses fonctionnalités et à ses caméras. Il ne peut ni modifier la configuration de Frigate ni le redémarrer ; la
configuration qui lui est envoyée ne contient ni adresses de flux ni identifiants de caméras.

Sécurité des comptes :

- mots de passe hachés (PBKDF2-SHA256, 600 000 itérations, sel aléatoire) dans `/config/users.conf` ;
- session dans un cookie signé (HttpOnly, SameSite, Secure en HTTPS) : 12 h, ou 30 jours avec « Se souvenir de moi » ;
  changer le mot de passe ou supprimer le compte ferme ses sessions ;
- 10 tentatives de connexion par minute et par adresse IP, 60 en tout ;
- les actions d'écriture (export, suppression, comptes) sont refusées si elles viennent d'un autre site.

En secours, depuis la console du conteneur (Unraid : icône du conteneur → *Console*) :

```sh
spyglass-passwd admin                  # crée le compte (administrateur) ou change son mot de passe
spyglass-passwd marie --role user      # crée un compte utilisateur
spyglass-passwd --delete marie         # supprime le compte
spyglass-passwd --list                 # liste les comptes
```

## Accès temporaires, journal et disponibilité

- **Accès temporaires** (Comptes) : un lien à envoyer, valable de 1 heure à 31 jours, limité aux fonctions Direct,
  Événements et Enregistrements et aux caméras choisies. Il ouvre Spyglass sans mot de passe jusqu'à l'expiration ;
  « Retirer » le désactive aussitôt. Les liens expirés sont effacés au bout de 7 jours.
- **Journal des connexions** (Comptes) : connexions réussies et échouées, déconnexions, liens ouverts ou refusés,
  changements de comptes, avec l'adresse IP et l'appareil. Fichier `/config/journal.log`, limité à 512 Ko.
- **Disponibilité des caméras** (Système) : Spyglass interroge Frigate chaque minute et garde 8 jours d'historique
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
- **Désactiver** : `SPYGLASS_BLUR=off`.

La détection automatique n'est qu'une aide : vérifier la vidéo avant de la diffuser.

## Notifications sur le téléphone

Chaque compte active les notifications sur ses appareils dans **Comptes → Notifications sur cet appareil** :
une notification avec la photo arrive quand Frigate signale quelque chose, et la toucher ouvre Spyglass.

- Réglages par appareil : caméras, *alertes seulement* ou *alertes et détections*, plage horaire (22:00 → 07:00…),
  *seulement quand la maison est en mode absent*, et **résumé de la nuit** chaque matin à l'heure choisie
  (nombre d'alertes et de détections depuis 21 h ; le toucher ouvre **Événements → Cette nuit**).
- Un compte ne reçoit que les caméras auxquelles il a droit.
- **HTTPS obligatoire** (c'est une exigence des navigateurs).
- **iPhone / iPad** (iOS 16.4 ou plus récent) : ouvrir Spyglass dans Safari → *Partager* → *Sur l'écran d'accueil*,
  puis activer les notifications depuis l'icône Spyglass.
- Fonctionnement : Spyglass suit les nouveaux événements de Frigate toutes les 5 secondes et les envoie par le
  service de notification du navigateur (Web Push, chiffré de bout en bout ; clés dans `/config/vigie`).
  Le conteneur doit pouvoir joindre Internet en HTTPS.

## Maison : absent / présent (Home Assistant)

L'état de la maison se change dans **Système → Réglages** (ou en touchant « Maison » en bas du menu), ou
automatiquement par Home Assistant. En mode absent :

- les téléphones réglés sur *seulement en mode absent* reçoivent les notifications ;
- les écrans ouverts avec un [lien kiosque](#écran-au-mur--lien-kiosque) passent en mode vigie (réglable).

Pour Home Assistant, **Système → Réglages → Afficher la configuration Home Assistant** donne le bloc à coller dans
`configuration.yaml` (avec le jeton) :

```yaml
rest_command:
  spyglass_absent:
    url: https://spyglass.exemple.fr/hook/presence
    method: POST
    headers:
      Authorization: "Bearer <jeton>"
    content_type: application/json
    payload: '{"state": "away"}'
  spyglass_present:
    url: https://spyglass.exemple.fr/hook/presence
    method: POST
    headers:
      Authorization: "Bearer <jeton>"
    content_type: application/json
    payload: '{"state": "home"}'
```

puis, dans une automatisation (départ de la dernière personne, alarme armée…), l'action `rest_command.spyglass_absent`.
« Nouveau jeton » invalide l'ancien.

## Écran au mur : lien kiosque

En mode **Modifier la disposition**, **Lien kiosque** copie l'adresse qui ouvre la vue affichée en plein écran,
sans menu ni barre : `https://…/#live?vue=Nuit&kiosque`. Ajouter `&vigie` lance aussi le mode vigie.
L'écran reste allumé. Pour quitter le kiosque sur l'appareil : appui long (2 s) dans le coin en haut à gauche.

Sur un ordinateur, le bouton **Plein écran** (ou la touche **F**) du direct cache aussi les onglets et les favoris.

## Recherche par description

**Explorer** propose une recherche en langage courant (« camion blanc », « personne avec un sac »). Elle utilise
la recherche sémantique de Frigate, à activer dans la configuration de Frigate :

```yaml
semantic_search:
  enabled: True
  model_size: small
```

Sans elle, Spyglass l'indique et les filtres habituels (caméra, objet, période, heures) restent disponibles.

## Caméras motorisées, son et interphone

Dans le plein écran d'une caméra :

- **Caméras motorisées** (ONVIF déclaré dans Frigate) : pavé pour orienter (maintenir pour bouger), zoom et positions
  mémorisées. Réservé aux comptes qui ont le droit *Piloter les caméras*.
- **Son** : bouton *Son* (ou haut-parleur sur la tuile) quand le flux go2rtc a du son. Un seul son à la fois.
- **Interphone** : bouton *Parler* sur les caméras avec haut-parleur (flux go2rtc avec retour audio, comme dans
  Frigate). Demande HTTPS et l'accès au micro. Depuis Internet, go2rtc doit pouvoir établir la connexion WebRTC
  (option `webrtc.candidates` de go2rtc dans Frigate).

## Accès depuis Internet

Spyglass peut être exposé derrière un reverse proxy HTTPS (Nginx Proxy Manager, Traefik, Caddy…). Recommandé :

1. **HTTPS obligatoire**, avec HSTS (dans Nginx Proxy Manager : *Force SSL* et *HSTS Enabled*).
2. **WebSockets activés** sur le proxy (nécessaire au direct).
3. **`TRUSTED_PROXIES`** réglé sur l'adresse du proxy, pour que Spyglass (limites de connexion, journal) voie
   l'adresse réelle des visiteurs.
4. *(Facultatif)* **Une authentification devant Spyglass** (Authelia, Authentik…) en plus de sa propre page de
   connexion. Elle bloque alors les liens d'accès temporaires et Home Assistant : exclure de la protection les
   chemins `/g/` et `/hook/presence` (règle *bypass* d'Authelia), qui ont leur propre jeton.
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
   name: local/spyglass-bf
   description: "Échecs de connexion répétés sur Spyglass"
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
| `vigie/layouts/` | Dispositions du direct de chaque compte |
| `vigie/push.json`, `vigie/vapid.pem` | Appareils abonnés aux notifications et clé d'envoi |
| `vigie/presence.json` | État de la maison et jeton Home Assistant |

## Mise à jour et sauvegarde

- **Unraid** : onglet Docker → *Check for updates* → *Apply update* (ou *Force Update* sur le conteneur).
  L'étiquette `:latest` est la dernière version publiée, reconstruite chaque semaine avec les correctifs de sécurité de nginx.
  `:dev` suit le développement : plus récente, mais moins éprouvée.
- **Docker** : `docker pull ghcr.io/bbtoff/spyglass:latest` puis recréer le conteneur
  (`docker compose up -d` avec Compose).
- **Sauvegarde** : **Système → Réglages → Télécharger une sauvegarde** (comptes, droits, accès temporaires,
  dispositions, notifications, maison) ; **Restaurer…** la recharge. Le dossier `/config` complet convient aussi.
- **Dispositions** : les vues et les caméras virtuelles sont enregistrées avec le compte, on les retrouve sur tous
  les navigateurs. Restent propres à chaque écran : la vue affichée, le mode vigie, la mise en avant, le menu caché,
  le mode Vidéo / Images (et par caméra), la qualité par caméra, *Auto*, *Remplir*, le panneau Événements et
  l'interface cachée.

## Passer de Vigie à Spyglass

Vigie s'appelle désormais **Spyglass for Frigate**. Rien n'est perdu : même dossier `/config`, mêmes comptes.

- Image : `ghcr.io/bbtoff/spyglass` (l'ancienne `ghcr.io/bbtoff/vigie` est encore publiée pendant la transition).
- Variables : `SPYGLASS_*` (les `VIGIE_*` restent acceptées).
- Commande de secours : `spyglass-passwd` (`vigie-passwd` fonctionne toujours).
- Sur Unraid : changer *Repository* en `ghcr.io/bbtoff/spyglass:latest` dans le conteneur existant, ou installer le
  nouveau template en gardant le même dossier de configuration.

## Dépannage

| Symptôme | Cause probable et solution |
|---|---|
| « Frigate injoignable » / pas d'image | `FRIGATE_URL` incorrecte, ou port 8971 (authentifié) au lieu de 5000. Tester depuis le serveur : `curl http://<ip>:5000/api/version` |
| Une tuile indique « vidéo indisponible · images 1/s » | La vidéo de cette caméra a échoué plusieurs fois (réseau, veille) : la tuile affiche des images en attendant et retente la vidéo toute seule (30 s, puis jusqu'à 2 min) |
| Le direct rame ou saccade | Trop de flux en pleine définition pour l'ordinateur ou la connexion : menu de la tuile (clic droit) → *Qualité* pour passer les caméras concernées sur le flux léger `camera_sub` ; l'incrustation de la tuile affiche résolution, images/s et retard |
| Le direct reste noir, les images fonctionnent | Flux H.265 non lu par le navigateur, ou WebSockets bloqués par le proxy. Passer en mode « Images », activer les WebSockets, ou déclarer un flux secondaire H.264 dans Frigate (`live.streams`) |
| Retour à la page de connexion après la connexion | Horloge du serveur décalée, ou cookie bloqué. En HTTPS derrière un proxy, vérifier que le proxy transmet `X-Forwarded-Proto` |
| Toutes les connexions semblent venir de la même adresse | `TRUSTED_PROXIES` ne contient pas l'adresse du reverse proxy |
| « Trop de tentatives » | 10 essais par minute et par adresse : patienter une minute |
| Un lien d'accès temporaire est refusé | Lien expiré ou retiré : en créer un nouveau dans Comptes |
| Lecture des enregistrements saccadée ou impossible | Segments sans piste audio ou très courts côté caméra : Spyglass bascule seul en lecture MP4 par tranches |
| La PiP n'a pas de zoom interactif | La PiP interactive demande HTTPS et Chrome / Edge ; sinon, ses boutons ⏮ / ⏭ dézooment / zooment |
| Disponibilité des caméras vide | L'historique commence à l'installation ; il se remplit minute par minute |
| Mot de passe administrateur perdu | Console du conteneur : `spyglass-passwd <nom>` |
| « Activer » les notifications ne fait rien | HTTPS requis ; sur iPhone, Spyglass doit être ajouté à l'écran d'accueil ; vérifier que les notifications du site ne sont pas bloquées |
| Pas de notification reçue | Bouton « Envoyer un test » ; vérifier les réglages (caméras, heures, mode absent) et que le conteneur joint Internet |
| La recherche par description ne marche pas | Activer `semantic_search` dans Frigate (voir plus haut) |
| « Parler » échoue depuis l'extérieur | Configurer `webrtc.candidates` de go2rtc dans Frigate avec l'adresse publique |

Le journal du conteneur (`docker logs spyglass`) indique les erreurs de démarrage, les échecs de connexion et l'état
du service de floutage.

## Construire l'image

```sh
docker build -t spyglass:latest .
```

L'image officielle est construite et testée par GitHub Actions à chaque modification de la branche `main`
(connexion, droits, invités, journal, floutage, dispositions, maison, sauvegarde), pour amd64 et arm64.
