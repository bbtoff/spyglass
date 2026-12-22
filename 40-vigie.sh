#!/bin/sh
# Génère la config nginx de Spyglass à partir des variables d'environnement et de /config.
set -e

# Nouveaux noms des variables (SPYGLASS_*) ; les anciens (VIGIE_*) restent acceptés
for _v in TITLE AUTH BLUR USER PASSWORD; do
  eval "if [ -n \"\${SPYGLASS_$_v+x}\" ]; then VIGIE_$_v=\"\$SPYGLASS_$_v\"; fi"
done

if [ -z "$FRIGATE_URL" ]; then
  echo "spyglass: ERREUR - la variable FRIGATE_URL est obligatoire (ex: http://192.168.0.2:5000)" >&2
  exit 1
fi
FRIGATE_URL="${FRIGATE_URL%/}"
case "$FRIGATE_URL" in
  http://*|https://*) ;;
  *) echo "spyglass: ERREUR - FRIGATE_URL doit commencer par http:// ou https://" >&2; exit 1 ;;
esac

# --- dossier de configuration persistant ---
CONF=/config
mkdir -p "$CONF"
if ! grep -qs " $CONF " /proc/mounts; then
  echo "spyglass: ATTENTION - /config n'est pas monté : les comptes seront perdus à la recréation du conteneur."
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
  echo "spyglass: nouvelle clé de session créée"
fi
SECRET=$(cat "$SECRET_FILE")

# Ancienne méthode : SPYGLASS_USER / SPYGLASS_PASSWORD créent le compte s'il n'existe pas encore
if [ -n "$VIGIE_USER" ] && [ -n "$VIGIE_PASSWORD" ]; then
  if cut -d: -f1 "$USERS" | grep -qxF -- "$VIGIE_USER"; then
    echo "spyglass: le compte \"$VIGIE_USER\" existe déjà ; SPYGLASS_PASSWORD est ignoré (utilise spyglass-passwd pour le changer)"
  else
    printf '%s\n' "$VIGIE_PASSWORD" | vigie-passwd "$VIGIE_USER" >/dev/null && \
      echo "spyglass: compte \"$VIGIE_USER\" créé à partir des variables. Conseil : vide maintenant SPYGLASS_PASSWORD."
  fi
elif [ -n "$VIGIE_USER" ] || [ -n "$VIGIE_PASSWORD" ]; then
  echo "spyglass: ATTENTION - SPYGLASS_USER et SPYGLASS_PASSWORD doivent être remplis ensemble ; ignorés"
fi

ACCOUNTS=$(grep -c ':pbkdf2-sha256\$' "$USERS" || true)
case "${VIGIE_AUTH:-on}" in
  off|OFF|false|0)
    AUTH=off
    echo "spyglass: ATTENTION - connexion désactivée (SPYGLASS_AUTH=off) : interface ouverte à tout le réseau" ;;
  *)
    AUTH=on
    if [ "$ACCOUNTS" -eq 0 ]; then
      echo "spyglass: aucun compte. Crée-en un : console du conteneur -> spyglass-passwd <nom>"
    else
      echo "spyglass: connexion obligatoire ($ACCOUNTS compte(s))"
    fi ;;
esac

# Proxys de confiance (adresses dont on accepte l'en-tête X-Forwarded-For)
REALIP=""
for net in $(echo "${TRUSTED_PROXIES:-10.0.0.0/8,172.16.0.0/12,192.168.0.0/16}" | tr ',' ' '); do
  case "$net" in *[!0-9a-fA-F.:/]*|"") echo "spyglass: TRUSTED_PROXIES : valeur ignorée ($net)"; continue ;; esac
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

# Politique de sécurité de la page : seuls nos propres scripts s'exécutent. On autorise l'empreinte exacte de
# chaque script de index.html et login.html ; un script injecté n'aurait pas la bonne.
HASHES=$(python3 - <<'PY'
import base64, hashlib, re
out = []
for f in ('index.html', 'login.html'):
    s = open('/usr/share/nginx/html/' + f, encoding='utf-8', newline='').read()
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
