#!/bin/sh
# Service local de floutage (visages, plaques) : écoute sur 127.0.0.1:8099, joint seulement via nginx.
# Nouveaux noms des variables (SPYGLASS_*) ; les anciens (VIGIE_*) restent acceptés
for _v in TITLE AUTH BLUR USER PASSWORD; do
  eval "if [ -n \"\${SPYGLASS_$_v+x}\" ]; then VIGIE_$_v=\"\$SPYGLASS_$_v\"; fi"
done
case "${VIGIE_BLUR:-on}" in
  off|OFF|false|0) echo "spyglass: floutage désactivé (SPYGLASS_BLUR=off)"; exit 0 ;;
esac
mkdir -p /config/floutes
chown nginx:nginx /config/floutes
chmod 750 /config/floutes
(
  while true; do
    setpriv --reuid=nginx --regid=nginx --init-groups python3 /opt/vigie/blur/server.py
    echo "spyglass: service de floutage arrêté, relance dans 5 s" >&2
    sleep 5
  done
) </dev/null &
echo "spyglass: service de floutage démarré (vidéos floutées dans /config/floutes)"
