#!/usr/bin/env bash
# Runs entirely on Hostinger so an interrupted runner cannot strand HTTP checking.
set -Eeuo pipefail
umask 077

web=$1 backups=$2 route=$3 origin=$4 run=$5 digest=$6
shift 6
result=blocked phase=preflight backed_up=false changed=false
http_status=null http_probe="" failure_phase=""

finish() {
    local code=$?
    trap - EXIT
    trap '' HUP INT TERM
    set +e
    if [[ "$result" != success && "$changed" == true ]]; then
        result=rollback_failed
        failure_phase=$phase
        phase=rollback
        if [[ -d "$old" ]]; then
            if cp -a -- "$record/before" "$record/restore" &&
                diff -qr -- "$record/before" "$record/restore" >/dev/null &&
                { [[ ! -e "$live" ]] || mv -T -- "$live" "$record/failed"; } &&
                mv -T -- "$record/restore" "$live" &&
                diff -qr -- "$record/before" "$live" >/dev/null; then
                result=rollback
            else
                # Recover the displaced original if the backup could not be staged.
                if { [[ ! -e "$live" ]] || mv -T -- "$live" "$record/failed"; } &&
                    mv -T -- "$old" "$live" && diff -qr -- "$record/before" "$live" >/dev/null; then
                    result=rollback
                fi
            fi
        elif [[ -f "$record/absent" ]]; then
            if [[ ! -e "$live" ]] || mv -T -- "$live" "$record/failed"; then
                result=rollback
            fi
        elif [[ -d "$live" && -d "$record/before" ]] &&
            diff -qr -- "$record/before" "$live" >/dev/null; then
            # Moving the original failed before the live path changed.
            result=blocked
        fi
    fi
    printf '{"outcome":"%s","phase":"%s","backup_verified":%s,"http_status":%s,"http_probe":"%s","failure_phase":"%s"}\n' \
        "$result" "$phase" "$backed_up" "$http_status" "$http_probe" "$failure_phase"
    [[ "$result" == success ]] && exit 0
    (( code != 0 )) && exit "$code"
    exit 1
}
trap finish EXIT
trap 'exit 1' HUP INT TERM

case "$route" in
    noviseye|idiem|healtheye-preview|salmon|finanzas|cartera|portfolio) ;;
    jarvis)
        [[ "$origin" == https://carlosvergaradelrio.online ]]
        [[ "$web" == "$HOME/domains/carlosvergaradelrio.online/public_html" ]]
        [[ "$backups" == "$HOME/.pmoa-backups/jarvis" ]]
        [[ $# == 3 && "$1" == index.html && "$2" == styles.css && "$3" == app.js ]]
        ;;
    *) exit 2 ;;
esac
[[ "$run" =~ ^[0-9]+-[0-9]+$ && "$digest" =~ ^[0-9a-f]{64}$ ]]
[[ "$origin" =~ ^https://[a-zA-Z0-9.-]+$ && $# -gt 0 ]]
[[ "$web" == /* && "$backups" == /* && "$backups" != / ]]
[[ "$web" == "$(realpath -e -- "$web")" && -d "$web" ]]
[[ "$backups" == "$(realpath -m -- "$backups")" ]]
[[ "$backups/" != "$web/"* && "$web/" != "$backups/"* ]]

live="$web/$route"
mkdir -p -- "$backups"
[[ "$(stat -c %d -- "$web")" == "$(stat -c %d -- "$backups")" ]]
[[ -O "$backups" && "$(stat -c %a -- "$backups")" == 700 ]]
[[ ! -L "$backups/.pmoa.lock" ]]
exec 9>>"$backups/.pmoa.lock"
flock -n 9
record="$backups/$route-$run"
mkdir -- "$record"
phase=backup
archive="$record/payload.tar"
stage="$record/stage"
old="$record/displaced"

[[ ! -L "$live" ]]
if [[ -e "$live" ]]; then
    [[ -d "$live" ]]
    [[ -z "$(find "$live" ! -type d ! -type f -print -quit)" ]]
    cp -a -- "$live" "$record/before"
    diff -qr -- "$live" "$record/before" >/dev/null
else
    touch -- "$record/absent"
fi
backed_up=true

phase=stage
cat > "$archive"
printf '%s  %s\n' "$digest" "$archive" | sha256sum --check --status
if [[ -d "$record/before" && "$route" != jarvis ]]; then
    cp -a -- "$record/before" "$stage"
else
    mkdir -m 755 -- "$stage"
fi
mkdir -- "$record/payload"
tar --extract --file="$archive" --directory="$record/payload" --no-same-owner --same-permissions
cp -a --remove-destination -- "$record/payload/." "$stage/"
chmod --reference="$record/before" "$stage" 2>/dev/null || {
    [[ -f "$record/absent" ]]
    chmod 755 "$stage"
}
declare -A expected
for probe in "$@"; do
    [[ "$route" == jarvis || "$probe" =~ ^([a-zA-Z0-9_-]+/)*[a-zA-Z0-9_-]+\.html$ ]]
    [[ -s "$stage/$probe" ]]
    expected[$probe]=$(sha256sum < "$stage/$probe")
done

phase=activate
changed=true
if [[ -d "$live" ]]; then
    mv -T -- "$live" "$old"
fi
mv -T -- "$stage" "$live"

phase=http
for probe in "$@"; do
    http_probe=$probe
    http_status=null
    url_path=$probe
    if [[ "$route" == jarvis && "$probe" == index.html ]]; then
        url_path=""
    fi
    status=$(curl --silent --show-error --proto '=https' --max-time 12 \
        --retry 2 --retry-max-time 35 --max-filesize 10000000 --output "$record/http-body" \
        --write-out '%{http_code}' -- "$origin/$route/$url_path?pmoa=$run")
    if [[ "$status" =~ ^[1-5][0-9]{2}$ ]]; then
        http_status=$status
    fi
    [[ "$status" == 200 ]]
    [[ "$(sha256sum < "$record/http-body")" == "${expected[$probe]}" ]]
done
result=success
rm -f -- "$record/http-body" "$archive" || true
rm -rf -- "$record/payload" || true
if [[ -d "$old" ]]; then
    rm -rf -- "$old" || true
fi
