# À faire — prochaines mises à jour

## Direct

- [ ] **Dispositions enregistrées dans le profil** : les vues (grille, tailles, caméras masquées,
  disposition portrait, réglages Remplir / Vidéo / Images) sont gardées sur le serveur avec le compte,
  et plus seulement dans le navigateur. On les retrouve sur un autre navigateur, un autre ordinateur
  ou après avoir vidé le cache.
  - à la première connexion, les vues déjà présentes dans le navigateur sont envoyées au profil
  - une modification faite ailleurs est reprise au prochain chargement de la page
  - les accès temporaires gardent leur vue réduite à la caméra partagée

## Enregistrements

- [ ] **Zoom dans la vidéo**, comme dans les tuiles du direct : molette ou pincement pour zoomer,
  glisser pour se déplacer, double-clic pour revenir à 1×. Le zoom reste en place pendant la lecture,
  le changement de vitesse et les sauts dans la frise.

## Fait

- [x] Zoom sur la frise des enregistrements (molette, pincement, boutons − / + / 24 h)
- [x] L'export ne déconnecte plus
- [x] Tablette en portrait : disposition dédiée, la grille remplit l'écran

- [x] Frise dans le direct, caméras synchronisées, recherche par période, mode vigie, mise en avant auto,
  état des caméras dans le temps, accès temporaires, journal des connexions

- [x] Floutage des exports : éditeur (zones, points clés, suivi, propositions automatiques)
- [x] Documentation : présentation (README) et installation / configuration (docs/INSTALLATION.md)
- [x] Direct : format de chaque caméra respecté, bouton « Remplir », plein écran (touche F),
  modification de la disposition sans décalage, grille jusqu'à 48 colonnes
- [x] Placement libre des tuiles : glisser n'importe où, redimensionner par tous les bords, modèles, « Tasser »

## Idées

- [ ] Notifications sur le téléphone (personne détectée), réglables par caméra et par horaire
- [ ] Mode « absent / présent » (pilotable depuis Home Assistant)
- [ ] Résumé du matin : ce qui s'est passé pendant la nuit


## Archive

- [x] **Frise des enregistrements sur une caméra** : quand on regarde une caméra en grand (plein écran
  ou caméra seule), afficher en bas la frise des 24 dernières heures (enregistré, alertes, détections).
  Un clic dans la frise relance la vidéo à ce moment, un bouton « Direct » revient au temps réel.
  Utilisable au doigt sur smartphone.
