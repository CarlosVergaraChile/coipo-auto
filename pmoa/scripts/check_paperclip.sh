#!/usr/bin/env bash
set -euo pipefail
umask 077
root=$(mktemp -d)
mkdir "$root/home"
if [[ -n "${PAPERCLIP_BIN:-}" ]]; then
  cli=$(realpath "$PAPERCLIP_BIN")
else
  npm install --prefix "$root" --no-audit --no-fund --ignore-scripts paperclipai@2026.1207.0
  npm rebuild --prefix "$root" @embedded-postgres/linux-x64
  cli="$root/node_modules/.bin/paperclipai"
fi
base=http://127.0.0.1:3100/api
stop() {
  kill -TERM "$pid" 2>/dev/null || true
  wait "$pid" || true
}
start() {
  if curl -s --max-time 2 "$base/health" >/dev/null; then
    echo 'Port 3100 already in use' >&2
    exit 1
  fi
  env -i HOME="$root/home" PATH="$PATH" CI=true PAPERCLIP_TELEMETRY_DISABLED=1 DO_NOT_TRACK=1 \
    "$cli" "$@" --data-dir "$root/data" --bind loopback >"$root/server.log" 2>&1 &
  pid=$!
  trap stop EXIT
  for _ in {1..120}; do
    kill -0 "$pid" || return 1
    if curl -fs --max-time 3 "$base/health" >/dev/null; then return 0; fi
    sleep 1
  done
  return 1
}
start onboard -y --no-install-service
issue=$(python3 -m pmoa.scripts.paperclip_smoke)
echo "Paperclip 2026.1207.0 integration passed, issue $issue"
stop
trap - EXIT
start run
curl -fs "$base/issues/$issue" | python3 -c 'import json,sys
issue = json.load(sys.stdin)
assert issue["id"] == sys.argv[1] and issue["status"] == "done"
print("Restart persistence passed")' "$issue"
