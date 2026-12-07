#!/bin/sh
# Service local de floutage (visages, plaques) : écoute sur 127.0.0.1:8099, joint seulement via nginx.
case "${VIGIE_BLUR:-on}" in
  off|OFF|false|0) echo "vigie: floutage désactivé (VIGIE_BLUR=off)"; exit 0 ;;
esac
mkdir -p /config/floutes
chown nginx:nginx /config/floutes
chmod 750 /config/floutes
(
  while true; do
    setpriv --reuid=nginx --regid=nginx --init-groups python3 /opt/vigie/blur/server.py
    echo "vigie: service de floutage arrêté, relance dans 5 s" >&2
    sleep 5
  done
) </dev/null &
echo "vigie: service de floutage démarré (vidéos floutées dans /config/floutes)"
