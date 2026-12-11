#!/usr/bin/env bash
# Start the isolated server and run a single mailbox batch from the same operator session.
set -euo pipefail
umask 077
: "${PAPERCLIP_BIN:?absolute path to paperclipai 2026.1207.0}"
: "${JARVIS_PAPERCLIP_HOME:?dedicated persistent directory outside the checkout}"
root=$(realpath -m "$JARVIS_PAPERCLIP_HOME")
mkdir -p "$root/home"
exec 9>"$root/operator.lock"
flock -n 9
if curl -s --max-time 2 http://127.0.0.1:3100/api/health >/dev/null; then
  echo "Port occupied" >&2
  exit 1
fi
args=(run)
if [[ ! -f "$root/data/instances/default/config.json" ]]; then
  args=(onboard -y --no-install-service)
fi
env -i HOME="$root/home" PATH="$PATH" CI=true PAPERCLIP_TELEMETRY_DISABLED=1 DO_NOT_TRACK=1 \
  "$PAPERCLIP_BIN" "${args[@]}" --data-dir "$root/data" --bind loopback >"$root/server-$$.log" 2>&1 &
pid=$!
trap 'kill -TERM "$pid" 2>/dev/null || true; wait "$pid" || true' EXIT
for _ in {1..120}; do
  kill -0 "$pid"
  if curl -fs --max-time 3 http://127.0.0.1:3100/api/health >/dev/null; then
    python3 -c 'from pmoa.paperclip import api
h = api("/health")
if h["status"] != "ok" or h["version"] != "2026.1207.0": raise SystemExit(1)'
    if [[ ! -s "$root/company" ]]; then
      python3 -c 'from pmoa.paperclip import provision; print(provision("COIPO JARVIS"))' >"$root/company.new"
      mv "$root/company.new" "$root/company"
    fi
    export JARVIS_PAPERCLIP_COMPANY="$(cat "$root/company")"
    if [[ ${1:-} == --init-only ]]; then
      python3 -c 'import os
from pmoa.paperclip import Board
print(sorted(Board(os.environ["JARVIS_PAPERCLIP_COMPANY"]).agents))'
    else
      python3 -m pmoa.scripts.run_jarvis_mailbox "$@"
    fi
    exit 0
  fi
  sleep 1
done
exit 1
