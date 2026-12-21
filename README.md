<p align="center">
  <img src="html/icon-192.png" width="88" alt="">
</p>

<h1 align="center">Spyglass for Frigate</h1>

<p align="center">
  <b>Une interface alternative pour <a href="https://frigate.video">Frigate NVR</a></b><br>
  Une grille de caméras qu'on dispose comme on veut, le zoom dans l'image, les notifications sur le téléphone,
  une vraie version smartphone, et des comptes avec des droits par fonction et par caméra.
</p>

<p align="center">
  <a href="https://github.com/bbtoff/spyglass/actions/workflows/docker.yml"><img src="https://github.com/bbtoff/spyglass/actions/workflows/docker.yml/badge.svg" alt="Image Docker"></a>
  <img src="https://img.shields.io/badge/Frigate-0.18-blue" alt="Frigate 0.18">
  <img src="https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white" alt="amd64 | arm64">
  <img src="https://img.shields.io/badge/Unraid-template-F15A2C" alt="Unraid">
</p>

![Le direct : grille personnalisable](docs/live.png)

## Pourquoi Spyglass ?

L'interface de Frigate est complète, mais pensée pour configurer et analyser. Spyglass est pensé pour **regarder** :
une page qui reste ouverte sur un écran, une appli sur le téléphone, et des accès pour la famille ou un voisin
sans leur donner les clés de Frigate.

Spyglass ne remplace pas Frigate : c'est un petit conteneur nginx qui sert la page et relaie l'API de Frigate.
Rien à installer dans Frigate, rien à modifier dans sa configuration.

## Ce qu'on peut faire

- **Interface en cadre** : bandeau en haut, navigation à gauche, derniers événements à droite, frise de relecture en bas, en panneaux de verre dépoli ; un bouton (ou la touche H) les fait glisser hors de l'écran pour ne garder que les caméras
- **Gestes** : double-clic / double-tap sur une tuile pour l'ouvrir en grand (et dans la vue en grand pour revenir), appui long ou clic droit pour ses réglages (vidéo ou images, qualité, incrustation, barre)

### Une grille qu'on dispose soi-même

- **Placement libre** : on attrape une tuile et on la pose où l'on veut, on la redimensionne par n'importe quel bord ;
  chaque tuile garde le format de sa caméra ; grille de 6 à 48 colonnes, modèles prêts à l'emploi
- Des **vues** (« Tout », « Nuit », « Extérieur »…) **enregistrées avec le compte** : on les retrouve sur tous les navigateurs
- **Lien kiosque** pour une tablette au mur ou une télé : la vue en plein écran, sans menu, écran toujours allumé
- **Son** par caméra, **interphone** sur les caméras équipées d'un haut-parleur, **pavé de commande** des caméras motorisées
- La vidéo en direct via go2rtc, ou des images rafraîchies chaque seconde pour économiser le réseau
- Les caméras qui détectent quelque chose s'entourent en orange, avec l'objet détecté
- Les bandeaux et la barre du haut disparaissent au bout de quelques secondes pour laisser toute la place à l'image

### Zoomer sans quitter la grille

Molette ou pincement pour zoomer dans une tuile, glisser pour se déplacer, double-clic pour revenir à 1×.
L'incrustation (PiP) a **son propre zoom** : la tuile garde la vue d'ensemble et un viseur orange montre la zone
agrandie dans la PiP ; on le déplace et on le redimensionne directement sur la tuile.

![Zoom dans une tuile](docs/zoom.png)

### Revoir ce qui s'est passé

| Événements | Lecture |
|---|---|
| ![Événements](docs/events.png) | ![Lecture d'un événement](docs/event-play.png) |
| Alertes et détections du jour, par caméra, avec « vu / non vu » ; **Cette nuit** : le résumé de 21 h au matin | Lecture, événement précédent / suivant, téléchargement du clip |

![Enregistrements](docs/recordings.png)

Frise de 24 h zoomable avec **aperçu de l'image au survol** (on retrouve un passage sans lancer la lecture ; fluide grâce aux vidéos d'aperçu basse définition de Frigate 0.14+),
sauts de 10 s / 1 min et d'un événement à l'autre (aussi au clavier : ← →, Maj, [ ]), zoom dans la vidéo,
lecture de 1× à 16×, création d'exports.

**Recherche par description** dans Explorer : « camion blanc », « personne avec un sac », « livreur »
(recherche sémantique de Frigate).

### Surveiller

- **Mode vigie** : les vues défilent toutes seules (10 s à 1 min), ou les caméras en grand s'il n'y a qu'une vue ;
  l'écran reste allumé. Idéal pour une tablette au mur.
- **Mise en avant automatique** : quand une caméra repère une personne ou un véhicule, elle passe en grand
  quelques secondes, puis la grille revient.
- **Frise dans le direct** : une caméra en grand affiche en bas les 24 dernières heures ; un clic pour revoir
- **Qualité par caméra** : pleine définition par défaut ; le réglage *Qualité* d'une tuile (menu ⋯) passe cette caméra en qualité réduite (flux `camera_sub` de go2rtc en vidéo, image de la détection en mode Images), au choix sur chaque appareil
- **Panneau Événements masquable** : la flèche en haut du panneau (ou la touche E) le cache, la languette sur le bord droit le fait revenir ; la grille reprend la place. Choix propre à chaque appareil
- **Disposition automatique** (bouton *Auto*, propre à chaque appareil) : les caméras de la vue occupent tout l'écran disponible, sans défilement ni bande noire. Chaque tuile prend le format de sa caméra, les tuiles sont réparties en rangées (ou en colonnes) choisies pour tomber au plus près de la taille de l'écran ; le petit écart restant est rattrapé en rognant à peine les bords. Suit la taille de la fenêtre
- **Caméras virtuelles** : un cadrage d'une caméra (zoom et position) ajouté à la grille comme une caméra à part. Menu ⋯ d'une tuile → *Créer une caméra virtuelle* (reprend le zoom en cours), ou bouton *+ Caméra virtuelle* dans la vue en grand une fois zoomé. Le cadrage se règle avec *Modifier le cadrage* (molette, glisser) puis *Valider* ; il est enregistré dans le profil. La relecture sous la grille et la vue en grand gardent le cadrage
- **Revoir sous la grille** : le bouton *Revoir* ouvre une frise sous la grille ; au survol chaque caméra affichée montre son image à cet instant, un clic les fait toutes rejouer ensemble (sauts ±10 s / ±1 min, événement précédent/suivant, vitesse 1–16×, ← → [ ] au clavier)
  un moment, « Direct » pour revenir au temps réel, « Exporter ces 2 minutes » pour garder le passage.
- **Notifications sur le téléphone** avec la photo, réglables par caméra, par horaire, ou seulement quand la maison
  est en **mode absent** (piloté par Home Assistant), et un **résumé de la nuit** chaque matin.

![Frise dans le direct](docs/live-timeline.png)

| Caméras synchronisées | Recherche par période |
|---|---|
| ![Caméras synchronisées](docs/sync.png) | ![Recherche par période](docs/explore.png) |
| Jusqu'à 4 caméras relues au même instant, pour suivre quelqu'un de l'allée à l'entrée | Du… au…, et une plage horaire : « les nuits, 22 h → 6 h » |

### Flouter avant de partager

Avant d'envoyer un export à quelqu'un, l'**éditeur de floutage** permet de masquer les visages et les plaques :

- on trace une zone (rectangle ou ellipse) directement sur la vidéo, avec un aperçu du flou ;
- on avance dans la vidéo et on déplace la zone : chaque déplacement crée un point clé et la zone glisse
  toute seule entre deux points ; **« Suivre la zone »** fait ce travail automatiquement ;
- **« Proposer automatiquement »** repère les têtes, les visages et les plaques : on garde, on ajuste, on supprime ;
- la vidéo floutée se calcule dans le conteneur, sans le son, et se télécharge depuis l'écran Exports.

![Éditeur de floutage](docs/editor.png)

Mode d'emploi, points clés et suivi : [docs/FLOUTAGE.md](docs/FLOUTAGE.md).

### Sur le téléphone

Une barre d'onglets en bas, une grille en 1 ou 2 colonnes, des images par défaut pour ménager la 4G,
la vidéo en plein écran d'un geste. S'installe sur l'écran d'accueil comme une appli.
Sur une tablette tenue en hauteur, chaque vue a sa propre disposition « portrait » qui remplit l'écran.

<p align="center"><img src="docs/mobile-duo.png" width="560" alt="Spyglass sur smartphone"></p>

### Des comptes et des droits

Une vraie page de connexion, des mots de passe hachés, et pour chaque compte : les fonctions autorisées
(direct, événements, enregistrements, exports, système…) et les caméras visibles. Les droits sont appliqués
**par le serveur**, pas seulement masqués dans la page.

Pour les administrateurs :

- **Accès temporaires** : un lien valable quelques heures ou jours, limité à certaines caméras et fonctions, révocable à tout moment.
- **Journal des connexions** : connexions réussies et échouées, liens ouverts, avec l'adresse IP et l'appareil.
- **Disponibilité des caméras** sur 7 jours, relevée chaque minute, avec les coupures simultanées (signe d'un souci réseau ou d'alimentation).
- **Sauvegarde** des réglages (comptes, droits, dispositions, notifications) en un fichier, et restauration.

| Accès temporaires et journal | Disponibilité des caméras |
|---|---|
| ![Accès temporaires et journal](docs/guests-journal.png) | ![Disponibilité des caméras](docs/availability.png) |

| Comptes | Système |
|---|---|
| ![Comptes](docs/accounts.png) | ![Système](docs/system.png) |

## Installer

Spyglass est une image Docker (amd64 et arm64) : `ghcr.io/bbtoff/spyglass:latest`. Il suffit de lui indiquer l'adresse
de Frigate.

```sh
docker run -d --name spyglass -p 8097:80 \
  -v /chemin/vers/spyglass:/config \
  -e FRIGATE_URL=http://192.168.0.2:5000 \
  -e SPYGLASS_USER=admin -e SPYGLASS_PASSWORD=change-moi \
  --restart unless-stopped ghcr.io/bbtoff/spyglass:latest
```

Puis ouvrir `http://<serveur>:8097` et se connecter. Sur Unraid, un template est fourni.

**➜ Installation sur Unraid, configuration, comptes, accès depuis Internet, mise à jour et dépannage :
[docs/INSTALLATION.md](docs/INSTALLATION.md)**

## Bon à savoir

- Spyglass ne modifie rien dans Frigate et n'enregistre aucune vidéo : il affiche ce que Frigate enregistre.
- Les vues sont enregistrées avec le compte ; la vue affichée et le mode vigie restent propres à chaque écran.
- Vous utilisiez **Vigie** ? C'est le même projet sous un nouveau nom : voir [Passer de Vigie à Spyglass](docs/INSTALLATION.md#passer-de-vigie-à-spyglass).
- Les prochaines améliorations prévues sont dans [TODO.md](TODO.md).

<sub>Spyglass n’est pas lié au projet Frigate ; « Frigate » est une marque de Frigate, Inc. Les images des caméras des captures sont des photos libres de
[Pexels](https://www.pexels.com/license/) (voir [docs/CREDITS.md](docs/CREDITS.md)), retouchées pour imiter une caméra de surveillance.</sub>
