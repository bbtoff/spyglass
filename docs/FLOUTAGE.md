# Flouter un export avec l'éditeur

L'éditeur de floutage masque les visages, les plaques ou toute autre zone d'un export avant de le partager.
On l'ouvre depuis **Exports → un export → Flouter…**. La vidéo d'origine n'est jamais modifiée : Spyglass crée une
copie floutée, sans le son, que l'on retrouve dans **Exports → Versions floutées**.

![Éditeur de floutage](editor.png)

## En bref

1. **Proposer automatiquement** (facultatif) : Spyglass propose des zones pour les têtes, les visages et les plaques.
2. **Vérifier** : on supprime les fausses propositions, on ajuste les autres, on ajoute celles qui manquent.
3. **Suivre** les zones qui bougent avec **Suivre la zone**.
4. **Créer la vidéo floutée**, puis la regarder avant de la diffuser.

## L'écran

| Élément | Rôle |
|---|---|
| **▭ Rectangle / ◯ Ellipse** | Choisir la forme puis tracer la zone sur la vidéo (ellipse pour un visage, rectangle pour une plaque) |
| **Proposer automatiquement** | Analyse la vidéo et propose des zones, en bleu, à vérifier |
| **Suivre la zone** | Fait suivre automatiquement la zone sélectionnée à partir de l'instant affiché |
| **Supprimer la zone** | Supprime la zone sélectionnée (touche Suppr) |
| **Début / Fin de la zone ici** | La zone commence ou s'arrête à l'instant affiché |
| **Frise du bas** | Une ligne par zone : la barre montre quand elle est active, les losanges sont ses points clés |
| **Créer la vidéo floutée** | Lance le calcul avec les zones posées |

Raccourcis : **Espace** lecture / pause · **← →** image par image · **Maj + ← →** une seconde · **Suppr** supprimer
la zone · **Échap** annuler l'outil ou fermer.

Le montage s'enregistre tout seul (« enregistré » à côté du titre) : on peut fermer l'éditeur et le reprendre plus tard.

## Poser et déplacer une zone

- Choisir **Rectangle** ou **Ellipse**, puis tracer sur la vidéo. La zone est créée pour 3 secondes à partir de
  l'instant affiché.
- Un clic sur une zone la sélectionne (contour orange). On la **déplace** en la faisant glisser et on la
  **redimensionne** par ses coins.
- Le flou affiché sur la vidéo est un aperçu. Le flou final est plus fort (pavés puis flou) et donc illisible.

## Les points clés : faire suivre une zone à la main

Une zone n'est pas figée : elle peut suivre une personne qui marche ou une voiture qui passe.

1. Placer la zone sur la personne au début.
2. Avancer dans la vidéo (lecture, **→** image par image ou **Maj + →** par seconde).
3. Déplacer la zone sur la nouvelle position : un **point clé** est créé à cet instant.
4. Recommencer quand la trajectoire change.

Entre deux points clés, la zone **glisse toute seule en ligne droite**. Pour quelqu'un qui traverse l'image en
ligne droite, deux ou trois points clés suffisent. Pour un trajet qui tourne, en mettre un à chaque changement de
direction.

Pour allonger ou raccourcir la durée d'une zone, tirer les extrémités de sa barre dans la frise, ou se placer au
bon instant et utiliser **Début / Fin de la zone ici**.

## Le suivi automatique (« Suivre la zone »)

Le suivi fait ce travail à ta place : il repère le contenu de la zone (un visage, une plaque…) et le retrouve image
après image, en posant un point clé toutes les 0,2 seconde, sur 10 secondes au plus à partir de l'instant affiché.

**Comment s'en servir :**

1. Placer la zone **bien ajustée** sur ce qu'il faut suivre, à un moment où c'est net et bien visible.
2. Cliquer sur **Suivre la zone**. Après quelques secondes, le message indique jusqu'où la zone a été suivie.
3. Lire ce passage pour vérifier.
4. Si le suivi **s'arrête** (« perdue ensuite ») ou **dérape** : aller à l'instant du décrochage, replacer la zone
   à la main, puis relancer **Suivre la zone** à partir de là. Les points clés du passage suivi sont remplacés,
   les autres sont gardés.
5. Pour un passage de plus de 10 secondes, relancer le suivi depuis la fin du passage précédent.

**Pourquoi le suivi décroche**, et que faire :

| Situation | Que faire |
|---|---|
| La personne se tourne (visage puis nuque) ou change de taille en s'approchant | Le suivi cherche ce qu'il a vu au départ : replacer et relancer au moment du changement, ou agrandir la zone |
| Quelque chose passe devant (porte, arbre, autre personne) | Relancer le suivi après le passage |
| Mouvement très rapide, image floue, nuit | Poser des points clés à la main sur ce passage |
| La zone est trop grande et contient surtout le décor | Le suivi « s'accroche » au décor et la zone ne bouge plus : resserrer la zone sur le visage ou la plaque |
| La zone est trop petite | Le suivi perd vite la cible : prendre un peu de marge autour |

La taille de la zone ne change pas pendant le suivi. Si la personne s'approche de la caméra, il faut agrandir la
zone de temps en temps (chaque redimensionnement crée un point clé).

## Les propositions automatiques

**Proposer automatiquement** analyse 3 images par seconde et propose :

- les **têtes** de chaque personne repérée (de face, de profil ou de dos) ;
- les **visages** repérés à part ;
- la zone où se trouve la **plaque** de chaque voiture, moto ou camion.

Les propositions apparaissent en **bleu** et suivent déjà les mouvements. Elles ne sont qu'un point de départ :
la détection peut se tromper (un objet pris pour une personne) ou manquer quelque chose (visage dans l'ombre,
plaque très inclinée). Une proposition modifiée devient une zone normale. Relancer l'analyse remplace les
propositions encore bleues, sans toucher aux zones déjà modifiées ou tracées à la main.

## Créer et récupérer la vidéo

- **Créer la vidéo floutée** ferme l'éditeur et lance le calcul. La progression s'affiche dans **Versions floutées**.
- Une fois prête : **Regarder**, **Télécharger** ou **Supprimer**.
- Le calcul applique seulement les zones posées, ce qui le rend rapide : de l'ordre de la durée de la vidéo en 4K, moins en 1080p.
  La vitesse se règle dans **Système → Réglages → Floutage** (Économe, Équilibré, Maximum).
- Le son est retiré, puisque les voix identifient aussi.

**Avant de diffuser une vidéo, toujours la regarder en entier.**
