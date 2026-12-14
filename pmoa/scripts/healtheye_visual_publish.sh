#!/usr/bin/env bash
set -euo pipefail

: "${HOSTINGER_HOST:?Missing HOSTINGER_HOST}"
: "${HOSTINGER_PORT:?Missing HOSTINGER_PORT}"
: "${HOSTINGER_USER:?Missing HOSTINGER_USER}"
: "${HOSTINGER_WEBROOT:?Missing HOSTINGER_WEBROOT}"
: "${HOSTINGER_FINGERPRINT:?Missing HOSTINGER_FINGERPRINT}"
: "${HOSTINGER_SSH_KEY:?Missing HOSTINGER_SSH_KEY}"

SOURCE_HTML="${SOURCE_HTML:-healtheye-lab-source/deployments/visual20.2-personal/index.html}"
test -f "$SOURCE_HTML"

public_hash() (
  local response status tunnel http
  response=$(mktemp)
  trap 'rm -f -- "$response"' EXIT
  status=$(curl --max-time 20 -sS --header 'Cache-Control: no-cache' \
    --output "$response" --write-out '%{http_connect} %{http_code}' \
    "https://carlosvergaradelrio.online/healtheye-visual/?check=${GITHUB_RUN_ID:-local}-$RANDOM") || {
    echo "Error de transporte al consultar carlosvergaradelrio.online/healtheye-visual/ (${status:-unknown})." >&2
    exit 1
  }
  read -r tunnel http <<< "$status"
  [[ "$http" == 200 && -s "$response" ]] || {
    echo "Visual HTTP $http, CONNECT $tunnel. Se requiere HTTP 200 y contenido." >&2
    exit 1
  }
  sha256sum "$response" | cut -d' ' -f1
)

key_file=$(mktemp)
known_hosts=$(mktemp)
trap 'rm -f -- "$key_file" "$known_hosts"' EXIT
umask 077
printf '%s\n' "$HOSTINGER_SSH_KEY" > "$key_file"
chmod 600 "$key_file"

ssh-keyscan -T 10 -t ed25519 -p "$HOSTINGER_PORT" "$HOSTINGER_HOST" > "$known_hosts" 2>/dev/null
test "$(ssh-keygen -lf "$known_hosts" | awk '{print $2}')" = "$HOSTINGER_FINGERPRINT"

remote() {
  ssh -i "$key_file" -o UserKnownHostsFile="$known_hosts" -o GlobalKnownHostsFile=/dev/null \
    -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -o BatchMode=yes \
    -o PasswordAuthentication=no -o ConnectTimeout=10 \
    -p "$HOSTINGER_PORT" "${HOSTINGER_USER}@${HOSTINGER_HOST}" "$@"
}

before=$(public_hash)
if [[ -n "${EXPECTED_BEFORE_SHA:-}" && "$before" != "$EXPECTED_BEFORE_SHA" ]]; then
  echo "SHA servido actual ($before) no coincide con expected_before_sha ($EXPECTED_BEFORE_SHA)." >&2
  exit 1
fi
after=$(sha256sum "$SOURCE_HTML" | cut -d' ' -f1)

dest="${HOSTINGER_WEBROOT%/}/healtheye-visual"
guard="set -eu
dest=$(printf '%q' "$dest")
cd \"\$dest\"
test \"\$(pwd -P)\" = \"\$dest\"
test -f index.html && test ! -L index.html || exit 1
test \"\$(stat -c %h index.html)\" = 1
hash() { sha256sum index.html | cut -d\" \" -f1; }"

remote "$guard
test \"\$(hash)\" = '$before'
grep -qi 'HealthEye' index.html"
echo "Visual verificado $before"

if [[ "$before" == "$after" ]]; then
  echo "Visual ya actualizado $after"
  exit 0
fi

backup_rel=".pmoa-backups/healtheye-visual/visual202-${GITHUB_RUN_ID:-local}-${GITHUB_RUN_ATTEMPT:-1}"
if ! remote "$guard
before=$before
after=$after
backup=\$HOME/$backup_rel
"'umask 077
mkdir -p "$backup"
cp -p index.html "$backup/index.html"
cmp index.html "$backup/index.html"
tmp=$(mktemp .visual202-XXXXXXXX)
trap "rm -f -- $tmp" EXIT
cat > "$tmp"
test "$(sha256sum "$tmp" | cut -d" " -f1)" = "$after"
chmod 644 "$tmp"
test "$(hash)" = "$before"
mv -f "$tmp" index.html' < "$SOURCE_HTML"; then
  echo "Sin confirmación SSH. Comprobando Visual y ~/$backup_rel/index.html." >&2
  confirmed=false
  for attempt in 1 2 3; do
    if remote "$guard
test \"\$(hash)\" = '$after'
test \"\$(sha256sum \"\$HOME/$backup_rel/index.html\" | cut -d' ' -f1)\" = '$before'" </dev/null; then
      confirmed=true
      break
    fi
    sleep 4
  done
  if [[ "$confirmed" != true ]]; then
    echo "Estado remoto sin confirmar. Se detiene sin sobrescribir Visual." >&2
    exit 1
  fi
fi

echo "Respaldo privado ~/$backup_rel/index.html"
for attempt in 1 2 3 4 5; do
  if served=$(public_hash) && [[ "$served" == "$after" ]]; then
    echo "Visual publicado $after"
    exit 0
  fi
  sleep 4
done

remote "$guard
test \"\$(hash)\" = '$after'
test \"\$(sha256sum \"\$HOME/$backup_rel/index.html\" | cut -d' ' -f1)\" = '$before'
tmp=\$(mktemp .restore-XXXXXXXX)
cp -p \"\$HOME/$backup_rel/index.html\" \"\$tmp\"
mv -f \"\$tmp\" index.html"
test "$(public_hash)" = "$before"
echo "Versión anterior restaurada" >&2
exit 1
