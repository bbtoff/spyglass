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

<p align="center"><a href="README.md">English</a> · <b>Français</b></p>

![Le direct : la grille remplit tout l'écran, une caméra virtuelle en bas à droite](docs/live.png)

## Pourquoi Spyglass ?

L'interface de Frigate est complète, mais pensée pour configurer et analyser. Spyglass est pensé pour **regarder** :
une page qui reste ouverte sur un écran, une appli sur le téléphone, et des accès pour la famille ou un voisin
sans leur donner les clés de Frigate.

Spyglass ne remplace pas Frigate : c'est un petit conteneur nginx qui sert la page et relaie l'API de Frigate.
Rien à installer dans Frigate, rien à modifier dans sa configuration. L'interface est en **français et en anglais**.

## Ce qu'on peut faire

### Une interface qui laisse la place à l'image

L'interface fait le tour de l'écran en panneaux de verre dépoli : bandeau en haut, navigation à gauche,
derniers événements à droite, frise de relecture en bas. Tout reste en place pour cliquer sans viser,
et tout s'escamote quand on veut seulement regarder :

- **Tout cacher** : le bouton en haut à droite (ou la touche **H**) fait glisser les panneaux hors de l'écran ; le bouton *Interface* les ramène
- **Panneau Événements** : la flèche en haut du panneau (ou la touche **E**) le range, une languette sur le bord droit le fait revenir ; la grille reprend la place
- La barre de chaque caméra apparaît au survol et se retire quand la souris ne bouge plus

| Interface cachée | Panneau Événements rangé |
|---|---|
| ![Interface cachée](docs/bars-off.png) | ![Panneau Événements rangé](docs/feed-off.png) |

### Une grille qui remplit l'écran… ou qu'on dispose soi-même

- **Auto** : les caméras de la vue occupent tout l'écran, sans défilement **ni bande noire**. Chaque tuile prend
  le format de sa caméra et Spyglass choisit la répartition en rangées (ou en colonnes) qui tombe au plus près de
  l'écran ; le petit écart restant est rattrapé en rognant à peine les bords. Tout se recalcule quand la fenêtre
  change de taille ou qu'on range un panneau.
- **Placement libre** (bouton *Disposition*) : on attrape une tuile et on la pose où l'on veut, on la redimensionne
  par n'importe quel bord ; grille de 6 à 48 colonnes, modèles prêts à l'emploi
- Des **vues** (« Tout », « Nuit », « Extérieur »…) **enregistrées avec le compte** : on les retrouve sur tous les navigateurs
- **Gestes** : double-clic (ou double-tap) sur une tuile pour l'ouvrir en grand, double-clic pour revenir ;
  **clic droit ou appui long** pour le menu de la tuile
- **Lien kiosque** pour une tablette au mur ou une télé : la vue en plein écran, sans menu, écran toujours allumé
- **Son** par caméra, **interphone** sur les caméras équipées d'un haut-parleur, **pavé de commande** des caméras motorisées
- Les caméras qui détectent quelque chose s'entourent en orange, avec l'objet détecté

Le **menu d'une tuile** règle chaque caméra séparément : vidéo en direct ou une image par seconde, **qualité**
(pleine définition par défaut, ou flux léger `camera_sub` de go2rtc), incrustation (PiP), barre de la tuile,
plein écran, et création d'une caméra virtuelle. Une incrustation discrète indique ce qu'on regarde
(`1920×1080 · 20 i/s · retard 0,4 s`).

![Le menu d'une tuile](docs/tile-menu.png)

### Caméras virtuelles

Un cadrage d'une caméra, ajouté à la grille **comme une caméra à part** : la porte d'entrée vue par la caméra
de l'allée, la boîte aux lettres, le portail…

- menu de la tuile → *Créer une caméra virtuelle* (reprend le zoom en cours), ou bouton *+ Caméra virtuelle*
  dans la vue en grand une fois zoomé ;
- *Modifier le cadrage* : molette et glisser directement sur la tuile, puis *Valider* ; le reste du temps le cadrage est verrouillé ;
- elle s'utilise comme les autres : vidéo ou images, son, alertes de sa caméra, vue en grand déjà cadrée,
  relecture sous la grille avec le même cadrage ; renommer et supprimer depuis son menu.

Le cadrage est enregistré avec le compte et reste juste quelle que soit la taille de la tuile.

![Cadrer une caméra virtuelle](docs/vcam.png)

### Zoomer sans quitter la grille

Molette ou pincement pour zoomer dans une tuile, glisser pour se déplacer, double-clic pour revenir à 1×.
L'incrustation (PiP) a **son propre zoom** : la tuile garde la vue d'ensemble et un viseur orange montre la zone
agrandie dans la PiP ; on le déplace et on le redimensionne directement sur la tuile.

![Zoom dans une tuile](docs/zoom.png)

### Revoir ce qui s'est passé

**Sous la grille**, la frise des 24 dernières heures de toutes les caméras : au survol, chaque tuile montre son image
à cet instant (vidéos d'aperçu de Frigate) ; un clic et toutes les caméras rejouent ensemble. Sauts ±10 s / ±1 min,
événement précédent / suivant, vitesse 1× à 16×, au clavier aussi (← → [ ]). *Direct* revient au temps réel.
Les boutons ne bougent pas d'un pixel entre le direct et la relecture.

![Revoir sous la grille](docs/grid-replay.png)

Une caméra **en grand** a la même frise, zoomable et qu'on fait glisser quand elle est zoomée.

![Frise dans la vue en grand](docs/live-timeline.png)

| Événements | Lecture |
|---|---|
| ![Événements](docs/events.png) | ![Lecture d'un événement](docs/event-play.png) |
| Alertes et détections du jour, par caméra, avec « vu / non vu » ; **Cette nuit** : le résumé de 21 h au matin | Lecture, événement précédent / suivant, téléchargement du clip |

![Enregistrements](docs/recordings.png)

**Enregistrements** s'ouvre sur le dernier événement. Frise de 24 h zoomable avec **aperçu de l'image au survol**,
sauts de 10 s / 1 min et d'un événement à l'autre (← →, Maj, [ ]), zoom dans la vidéo, lecture de 1× à 16×,
création d'exports. Les sauts restent fiables même sur une caméra qui n'enregistre qu'au mouvement : on atterrit
sur de l'image, pas dans un trou.

| Caméras synchronisées | Recherche par période |
|---|---|
| ![Caméras synchronisées](docs/sync.png) | ![Recherche par période](docs/explore.png) |
| Jusqu'à 4 caméras relues au même instant, pour suivre quelqu'un de l'allée à l'entrée | Du… au…, et une plage horaire : « les nuits, 22 h → 6 h » |

**Recherche par description** dans Explorer : « camion blanc », « personne avec un sac », « livreur »
(recherche sémantique de Frigate).

### Surveiller

- **Mode vigie** : les vues défilent toutes seules (10 s à 1 min), ou les caméras en grand s'il n'y a qu'une vue ;
  l'écran reste allumé. Idéal pour une tablette au mur.
- **Mise en avant automatique** : quand une caméra repère une personne ou un véhicule, elle passe en grand
  quelques secondes, puis la grille revient.
- **Notifications sur le téléphone** avec la photo, réglables par caméra, par horaire, ou seulement quand la maison
  est en **mode absent** (piloté par Home Assistant), et un **résumé de la nuit** chaque matin.
- **Une page qui tient des jours** : si la vidéo d'une caméra se coupe (réseau, veille du PC), la tuile passe en
  images le temps qu'il faut et retente la vidéo toute seule.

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
la frise de relecture sous la grille, la vidéo en plein écran d'un geste. S'installe sur l'écran d'accueil comme une appli.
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
[docs/INSTALLATION.fr.md](docs/INSTALLATION.fr.md)**

## Bon à savoir

- Spyglass ne modifie rien dans Frigate et n'enregistre aucune vidéo : il affiche ce que Frigate enregistre.
- Les vues et les caméras virtuelles sont enregistrées avec le compte ; la vue affichée, le mode vigie, *Auto*, *Remplir*, la qualité par caméra et le panneau Événements restent propres à chaque écran.
- Vous utilisiez **Vigie** ? C'est le même projet sous un nouveau nom : voir [Passer de Vigie à Spyglass](docs/INSTALLATION.fr.md#passer-de-vigie-à-spyglass).
- C'est un projet personnel, développé avec l'aide de Claude (l'IA d'Anthropic) et testé au quotidien sur un serveur Unraid avec 9 caméras. Questions et retours : [Issues](https://github.com/bbtoff/spyglass/issues) ou [sujet d'aide du forum Unraid](https://forums.unraid.net/topic/201698-support-spyglass-for-frigate/).
- Avant de l'exposer sur Internet, lire [les recommandations](docs/INSTALLATION.fr.md#accès-depuis-internet) et [SECURITY.md](SECURITY.md).

## Licence

Spyglass est publié sous [licence MIT](LICENSE). Les composants de l'image Docker gardent la leur : voir [docs/CREDITS.md](docs/CREDITS.md).

<sub>Spyglass n’est pas lié au projet Frigate ; « Frigate » est une marque de Frigate, Inc. Les images des caméras des captures sont des photos libres de
[Pexels](https://www.pexels.com/license/) (voir [docs/CREDITS.md](docs/CREDITS.md)), retouchées pour imiter une caméra de surveillance.</sub>
