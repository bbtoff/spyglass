#!/bin/sh
# Génère la config nginx de Spyglass à partir des variables d'environnement et de /config.
set -e

# Nouveaux noms des variables (SPYGLASS_*) ; les anciens (VIGIE_*) restent acceptés
for _v in TITLE AUTH BLUR USER PASSWORD LANG; do
  eval "if [ -n \"\${SPYGLASS_$_v+x}\" ]; then VIGIE_$_v=\"\$SPYGLASS_$_v\"; fi"
done

if [ -z "$FRIGATE_URL" ]; then
  echo "spyglass: ERROR - the FRIGATE_URL variable is required (e.g. http://192.168.0.2:5000)" >&2
  exit 1
fi
FRIGATE_URL="${FRIGATE_URL%/}"
case "$FRIGATE_URL" in
  http://*|https://*) ;;
  *) echo "spyglass: ERROR - FRIGATE_URL must start with http:// or https://" >&2; exit 1 ;;
esac

# --- dossier de configuration persistant ---
CONF=/config
mkdir -p "$CONF"
if ! grep -qs " $CONF " /proc/mounts; then
  echo "spyglass: WARNING - /config is not mounted: accounts will be lost when the container is recreated."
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
  (umask 077; head -c 32 /dev/urandom | od -An -tx1 | tr -d ' \n' > "$SECRET_FILE")
  chmod 600 "$SECRET_FILE"
  echo "spyglass: new session key created"
fi
SECRET=$(cat "$SECRET_FILE")

# Ancienne méthode : SPYGLASS_USER / SPYGLASS_PASSWORD créent le compte s'il n'existe pas encore
if [ -n "$VIGIE_USER" ] && [ -n "$VIGIE_PASSWORD" ]; then
  if cut -d: -f1 "$USERS" | grep -qxF -- "$VIGIE_USER"; then
    echo "spyglass: account \"$VIGIE_USER\" already exists; SPYGLASS_PASSWORD is ignored (use spyglass-passwd to change it)"
  else
    printf '%s\n' "$VIGIE_PASSWORD" | vigie-passwd "$VIGIE_USER" >/dev/null && \
      echo "spyglass: account \"$VIGIE_USER\" created from the variables. Tip: empty SPYGLASS_PASSWORD now."
  fi
elif [ -n "$VIGIE_USER" ] || [ -n "$VIGIE_PASSWORD" ]; then
  echo "spyglass: WARNING - SPYGLASS_USER and SPYGLASS_PASSWORD must be set together; ignored"
fi

ACCOUNTS=$(grep -c ':pbkdf2-sha256\$' "$USERS" || true)
case "${VIGIE_AUTH:-on}" in
  off|OFF|false|0)
    AUTH=off
    echo "spyglass: WARNING - sign-in turned off (SPYGLASS_AUTH=off): anyone on the network can open the interface" ;;
  *)
    AUTH=on
    if [ "$ACCOUNTS" -eq 0 ]; then
      echo "spyglass: no account yet. Create one: container console -> spyglass-passwd <name>"
    else
      echo "spyglass: sign-in required ($ACCOUNTS account(s))"
    fi ;;
esac

# Proxys de confiance (adresses dont on accepte l'en-tête X-Forwarded-For)
REALIP=""
for net in $(echo "${TRUSTED_PROXIES:-10.0.0.0/8,172.16.0.0/12,192.168.0.0/16}" | tr ',' ' '); do
  case "$net" in *[!0-9a-fA-F.:/]*|"") echo "spyglass: TRUSTED_PROXIES: value ignored ($net)"; continue ;; esac
  REALIP="${REALIP}    set_real_ip_from ${net};\n"
done

# Adresse de Frigate pour les services Python
printf '%s' "$FRIGATE_URL" > /etc/vigie/frigate-url

# Langue par défaut : celle du navigateur, ou SPYGLASS_LANG=fr / en
case "${VIGIE_LANG:-auto}" in fr|FR) LANGV=fr ;; en|EN) LANGV=en ;; *) LANGV='$vigie_lang_browser' ;; esac

sed -e "s#__LANG__#${LANGV}#g" \
    -e "s#__FRIGATE_URL__#${FRIGATE_URL}#g" \
    -e "s#__REALIP__#${REALIP}#g" \
    -e "s#__SECRET__#${SECRET}#g" \
    -e "s#__AUTH__#${AUTH}#g" \
    /etc/vigie/default.conf.in > /etc/nginx/conf.d/default.conf
chmod 640 /etc/nginx/conf.d/default.conf

# Politique de sécurité de la page : seuls nos propres scripts s'exécutent. On autorise l'empreinte exacte de
# chaque script de nos pages ; un script injecté n'aurait pas la bonne.
HASHES=$(python3 - <<'PY'
import base64, glob, hashlib, re
out = []
for f in sorted(glob.glob('/usr/share/nginx/html/*.html') + glob.glob('/usr/share/nginx/html/en/*.html')):
    s = open(f, encoding='utf-8', newline='').read()
    for m in re.finditer(r'<script>(.*?)</script>', s, re.S):
        out.append("'sha256-" + base64.b64encode(hashlib.sha256(m.group(1).encode()).digest()).decode() + "'")
print(' '.join(out))
PY
)
sed -e "s#__SCRIPT_HASHES__#${HASHES}#" /etc/vigie/headers.conf.in > /etc/vigie/headers.conf

# Réglages lus par la page (échappement JSON minimal des guillemets et antislashs)
json() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g'; }
printf 'window.VIGIE = { title: "%s", version: "%s" };\n' "$(json "${VIGIE_TITLE:-}")" "$(json "${VIGIE_VERSION:-dev}")" > /usr/share/nginx/html/config.js

echo "spyglass: Frigate = $FRIGATE_URL"
