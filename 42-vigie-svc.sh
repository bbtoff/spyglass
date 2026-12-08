#!/bin/sh
# Service local de Spyglass (dispositions, notifications, maison, caméras motorisées, sauvegarde) :
# écoute sur 127.0.0.1:8098, joint seulement via nginx.
# Nouveaux noms des variables (SPYGLASS_*) ; les anciens (VIGIE_*) restent acceptés
for _v in TITLE AUTH BLUR USER PASSWORD; do
  eval "if [ -n \"\${SPYGLASS_$_v+x}\" ]; then VIGIE_$_v=\"\$SPYGLASS_$_v\"; fi"
done
mkdir -p /config/vigie/layouts
chown -R nginx:nginx /config/vigie
chmod 750 /config/vigie /config/vigie/layouts
(
  while true; do
    setpriv --reuid=nginx --regid=nginx --init-groups python3 /opt/vigie/svc/vigie.py
    echo "spyglass: service local arrêté, relance dans 5 s" >&2
    sleep 5
  done
) </dev/null &
echo "spyglass: service local démarré (données dans /config/vigie)"
