<p align="center">
  <img src="html/icon-192.png" width="88" alt="">
</p>

<h1 align="center">Vigie</h1>

<p align="center">
  <b>Une interface alternative pour <a href="https://frigate.video">Frigate NVR</a></b><br>
  Une grille de caméras qu'on dispose comme on veut, le zoom dans l'image, une vraie version smartphone,
  et des comptes avec des droits par fonction et par caméra.
</p>

<p align="center">
  <a href="https://github.com/bbtoff/Vigie/actions/workflows/docker.yml"><img src="https://github.com/bbtoff/Vigie/actions/workflows/docker.yml/badge.svg" alt="Image Docker"></a>
  <img src="https://img.shields.io/badge/Frigate-0.18-blue" alt="Frigate 0.18">
  <img src="https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white" alt="amd64 | arm64">
  <img src="https://img.shields.io/badge/Unraid-template-F15A2C" alt="Unraid">
</p>

![Le direct : grille personnalisable](docs/live.png)

## Pourquoi Vigie ?

L'interface de Frigate est complète, mais pensée pour configurer et analyser. Vigie est pensée pour **regarder** :
une page qui reste ouverte sur un écran, une appli sur le téléphone, et des accès pour la famille ou un voisin
sans leur donner les clés de Frigate.

Vigie ne remplace pas Frigate : c'est un petit conteneur nginx qui sert la page et relaie l'API de Frigate.
Rien à installer dans Frigate, rien à modifier dans sa configuration.

## Ce qu'on peut faire

### Une grille qu'on dispose soi-même

- Taille et position libres pour chaque caméra, sur une grille de 12 colonnes
- Des **vues** enregistrées (« Tout », « Nuit », « Extérieur »…), avec les caméras masquées de son choix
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
| Alertes et détections du jour, par caméra, avec « vu / non vu » | Lecture, événement précédent / suivant, téléchargement du clip |

![Enregistrements](docs/recordings.png)

Frise de 24 h zoomable, lecture de 1× à 16×, création d'exports.

### Surveiller

- **Mode vigie** : les vues défilent toutes seules (10 s à 1 min), ou les caméras en grand s'il n'y a qu'une vue ;
  l'écran reste allumé. Idéal pour une tablette au mur.
- **Mise en avant automatique** : quand une caméra repère une personne ou un véhicule, elle passe en grand
  quelques secondes, puis la grille revient.
- **Frise dans le direct** : une caméra en grand affiche en bas les 24 dernières heures ; un clic pour revoir
  un moment, « Direct » pour revenir au temps réel.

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

<p align="center"><img src="docs/mobile-duo.png" width="560" alt="Vigie sur smartphone"></p>

### Des comptes et des droits

Une vraie page de connexion, des mots de passe hachés, et pour chaque compte : les fonctions autorisées
(direct, événements, enregistrements, exports, système…) et les caméras visibles. Les droits sont appliqués
**par le serveur**, pas seulement masqués dans la page.

Pour les administrateurs :

- **Accès temporaires** : un lien valable quelques heures ou jours, limité à certaines caméras et fonctions, révocable à tout moment.
- **Journal des connexions** : connexions réussies et échouées, liens ouverts, avec l'adresse IP et l'appareil.
- **Disponibilité des caméras** sur 7 jours, relevée chaque minute, avec les coupures simultanées (signe d'un souci réseau ou d'alimentation).

| Accès temporaires et journal | Disponibilité des caméras |
|---|---|
| ![Accès temporaires et journal](docs/guests-journal.png) | ![Disponibilité des caméras](docs/availability.png) |

| Comptes | Système |
|---|---|
| ![Comptes](docs/accounts.png) | ![Système](docs/system.png) |

## Installer

Vigie est une image Docker (amd64 et arm64) : `ghcr.io/bbtoff/vigie:latest`. Il suffit de lui indiquer l'adresse
de Frigate.

```sh
docker run -d --name vigie -p 8097:80 \
  -v /chemin/vers/vigie:/config \
  -e FRIGATE_URL=http://192.168.0.2:5000 \
  -e VIGIE_USER=admin -e VIGIE_PASSWORD=change-moi \
  --restart unless-stopped ghcr.io/bbtoff/vigie:latest
```

Puis ouvrir `http://<serveur>:8097` et se connecter. Sur Unraid, un template est fourni.

**➜ Installation sur Unraid, configuration, comptes, accès depuis Internet, mise à jour et dépannage :
[docs/INSTALLATION.md](docs/INSTALLATION.md)**

## Bon à savoir

- Vigie ne modifie rien dans Frigate et n'enregistre aucune vidéo : il affiche ce que Frigate enregistre.
- La disposition des caméras est enregistrée dans le navigateur : chaque appareil garde la sienne.
- Les prochaines améliorations prévues sont dans [TODO.md](TODO.md).

<sub>Vigie n’est pas lié au projet Frigate. Les images des caméras des captures sont des photos libres de
[Pexels](https://www.pexels.com/license/) (voir [docs/CREDITS.md](docs/CREDITS.md)), retouchées pour imiter une caméra de surveillance.</sub>
