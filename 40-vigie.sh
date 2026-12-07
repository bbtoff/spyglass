#!/bin/sh
# Génère la config nginx de Vigie à partir des variables d'environnement et de /config.
set -e

if [ -z "$FRIGATE_URL" ]; then
  echo "vigie: ERREUR - la variable FRIGATE_URL est obligatoire (ex: http://192.168.0.2:5000)" >&2
  exit 1
fi
FRIGATE_URL="${FRIGATE_URL%/}"
case "$FRIGATE_URL" in
  http://*|https://*) ;;
  *) echo "vigie: ERREUR - FRIGATE_URL doit commencer par http:// ou https://" >&2; exit 1 ;;
esac

# --- dossier de configuration persistant ---
CONF=/config
mkdir -p "$CONF"
if ! grep -qs " $CONF " /proc/mounts; then
  echo "vigie: ATTENTION - /config n'est pas monté : les comptes seront perdus à la recréation du conteneur."
fi
USERS="$CONF/users.conf"
PERMS="$CONF/permissions.json"
GUESTS="$CONF/guests.json"
JOURNAL="$CONF/journal.log"
HISTORY="$CONF/camera-history.json"
touch "$USERS" "$JOURNAL"
[ -s "$PERMS" ] || echo '{}' > "$PERMS"
[ -s "$GUESTS" ] || echo '{}' > "$GUESTS"
[ -s "$HISTORY" ] || echo '{}' > "$HISTORY"
chown root:nginx "$USERS" "$PERMS" "$GUESTS" "$JOURNAL" "$HISTORY" 2>/dev/null || true
chmod 660 "$USERS" "$PERMS" "$GUESTS" "$JOURNAL" "$HISTORY"

# Clé de signature des sessions (créée une fois, conservée dans /config)
SECRET_FILE="$CONF/.session-key"
if [ ! -s "$SECRET_FILE" ]; then
  head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$SECRET_FILE"
  chmod 600 "$SECRET_FILE"
  echo "vigie: nouvelle clé de session créée"
fi
SECRET=$(cat "$SECRET_FILE")

# Ancienne méthode : VIGIE_USER / VIGIE_PASSWORD créent le compte s'il n'existe pas encore
if [ -n "$VIGIE_USER" ] && [ -n "$VIGIE_PASSWORD" ]; then
  if grep -q "^$VIGIE_USER:" "$USERS"; then
    echo "vigie: le compte \"$VIGIE_USER\" existe déjà ; VIGIE_PASSWORD est ignoré (utilise vigie-passwd pour le changer)"
  else
    printf '%s\n' "$VIGIE_PASSWORD" | vigie-passwd "$VIGIE_USER" >/dev/null && \
      echo "vigie: compte \"$VIGIE_USER\" créé à partir des variables. Conseil : vide maintenant VIGIE_PASSWORD."
  fi
elif [ -n "$VIGIE_USER" ] || [ -n "$VIGIE_PASSWORD" ]; then
  echo "vigie: ATTENTION - VIGIE_USER et VIGIE_PASSWORD doivent être remplis ensemble ; ignorés"
fi

ACCOUNTS=$(grep -c ':pbkdf2-sha256\$' "$USERS" || true)
case "${VIGIE_AUTH:-on}" in
  off|OFF|false|0)
    AUTH=off
    echo "vigie: ATTENTION - connexion désactivée (VIGIE_AUTH=off) : interface ouverte à tout le réseau" ;;
  *)
    AUTH=on
    if [ "$ACCOUNTS" -eq 0 ]; then
      echo "vigie: aucun compte. Crée-en un : console du conteneur -> vigie-passwd <nom>"
    else
      echo "vigie: connexion obligatoire ($ACCOUNTS compte(s))"
    fi ;;
esac

# Proxys de confiance (adresses dont on accepte l'en-tête X-Forwarded-For)
REALIP=""
for net in $(echo "${TRUSTED_PROXIES:-10.0.0.0/8,172.16.0.0/12,192.168.0.0/16}" | tr ',' ' '); do
  case "$net" in *[!0-9a-fA-F.:/]*|"") echo "vigie: TRUSTED_PROXIES : valeur ignorée ($net)"; continue ;; esac
  REALIP="${REALIP}    set_real_ip_from ${net};\n"
done

# Adresse de Frigate pour le relevé périodique (njs), et résolveur DNS si c'est un nom d'hôte
printf '%s' "$FRIGATE_URL" > /etc/vigie/frigate-url
NS=$(awk '/^nameserver/{print $2; exit}' /etc/resolv.conf 2>/dev/null)
case "$NS" in *:*) NS="[$NS]" ;; esac
RESOLVER=""
[ -n "$NS" ] && RESOLVER="resolver $NS valid=60s ipv6=off;"

sed -e "s#__FRIGATE_URL__#${FRIGATE_URL}#g" \
    -e "s#__RESOLVER__#${RESOLVER}#g" \
    -e "s#__REALIP__#${REALIP}#g" \
    -e "s#__SECRET__#${SECRET}#g" \
    -e "s#__AUTH__#${AUTH}#g" \
    /etc/vigie/default.conf.in > /etc/nginx/conf.d/default.conf
chmod 640 /etc/nginx/conf.d/default.conf

# Réglages lus par la page (échappement JSON minimal des guillemets et antislashs)
json() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }
printf 'window.VIGIE = { title: "%s", version: "%s" };\n' "$(json "${VIGIE_TITLE:-}")" "$(json "${VIGIE_VERSION:-dev}")" > /usr/share/nginx/html/config.js

echo "vigie: Frigate = $FRIGATE_URL"
