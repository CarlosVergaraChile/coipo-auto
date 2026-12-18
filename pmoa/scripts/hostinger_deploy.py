"""Package committed static content, pin Hostinger SSH and record the result."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tarfile
import tempfile


ROUTES = {
    "noviseye": ("noviseye", ("index.html",)),
    "idiem": ("idiem", ("index.html",)),
    "healtheye-preview": ("healtheye", ("index.html",)),
    "salmon": ("salmon", ("index.html",)),
    "finanzas": ("finanzas", ("novis/novis_v16.html", "equifax/index.html")),
    "cartera": ("index.html", ("index.html",)),
    "portfolio": ("portfolio", ("index.html",)),
    "jarvis": ("jarvis", ("index.html", "styles.css", "app.js")),
}
JARVIS_ORIGIN = "https://carlosvergaradelrio.online"
EVIDENCE = Path("pmoa/state/hostinger_deploy_evidence.json")


class Blocked(Exception):
    pass


def check_request(route, confirmed):
    route = route.removesuffix("/")
    if route not in ROUTES:
        raise Blocked("route_not_allowed")
    if confirmed != "true":
        raise Blocked("production_not_confirmed")
    return route


def package(source, route, target):
    source_name, probes = ROUTES[route]
    content = source / source_name
    if content.is_symlink() or not content.exists():
        raise Blocked("source_unavailable")
    entries = [(content, "index.html")] if content.is_file() else [
        (entry, entry.relative_to(content).as_posix()) for entry in sorted(content.rglob("*"))
    ]
    if route == "jarvis" and {name for _, name in entries} != set(probes):
        raise Blocked("unexpected_jarvis_payload")
    files = set()
    with tarfile.open(target, "w", dereference=True) as archive:
        for path, name in entries:
            if path.is_symlink() or not (path.is_dir() or path.is_file()):
                raise Blocked("unsupported_source_entry")
            entry = archive.gettarinfo(str(path), arcname=name)
            entry.mode = 0o755 if entry.isdir() else 0o644
            entry.uid = entry.gid = 0
            entry.uname = entry.gname = ""
            if entry.isfile():
                with path.open("rb") as data:
                    archive.addfile(entry, data)
                if entry.size:
                    files.add(name)
            else:
                archive.addfile(entry)
    if not set(probes) <= files:
        raise Blocked("source_probe_missing")
    with target.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def pinned_ssh(directory, env):
    host = env.get("HOSTINGER_HOST", "")
    username = env.get("HOSTINGER_USER", "")
    port = env.get("HOSTINGER_PORT", "")
    fingerprint = env.get("HOSTINGER_FINGERPRINT", "")
    key = env.get("HOSTINGER_SSH_KEY", "")
    if (not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*", host)
            or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_-]*", username)
            or not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535
            or not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", fingerprint) or not key):
        raise Blocked("ssh_configuration_missing_or_invalid")
    scanned = subprocess.run(
        ["ssh-keyscan", "-T", "10", "-p", port, "-t", "ed25519", host],
        capture_output=True, timeout=20, check=True,
    )
    known_hosts = directory / "known_hosts"
    known_hosts.write_bytes(scanned.stdout)
    found = subprocess.run(
        ["ssh-keygen", "-lf", str(known_hosts), "-E", "sha256"],
        capture_output=True, text=True, timeout=10, check=True,
    )
    fingerprints = [line.split()[1] for line in found.stdout.splitlines()]
    if fingerprints != [fingerprint]:
        raise Blocked("ssh_fingerprint_mismatch")
    identity = directory / "deploy-key"
    with open(identity, "x", opener=lambda path, flags: os.open(path, flags, 0o600)) as file:
        file.write(key.rstrip() + "\n")
    return [
        "ssh", "-p", port, "-i", str(identity), "-o", "IdentitiesOnly=yes",
        "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-o", f"UserKnownHostsFile={known_hosts}", "-o", "GlobalKnownHostsFile=/dev/null",
        "-o", "HostKeyAlgorithms=ssh-ed25519", "-o", "ConnectTimeout=10",
        f"{username}@{host}",
    ]


def deploy(source, route, env, evidence):
    run = f"{env.get('GITHUB_RUN_ID', '')}-{env.get('GITHUB_RUN_ATTEMPT', '')}"
    sha = env.get("HOSTINGER_SOURCE_SHA", "")
    web, backups, origin = (env.get(f"HOSTINGER_{name}", "") for name in ("WEBROOT", "BACKUP_ROOT", "ORIGIN"))
    if route == "jarvis" and (
        origin != JARVIS_ORIGIN or not web.endswith("/domains/carlosvergaradelrio.online/public_html")
        or env.get("GITHUB_REPOSITORY") != "CarlosVergaraChile/coipo-auto"
        or env.get("GITHUB_REF") != "refs/heads/main" or sha != env.get("GITHUB_SHA")
    ):
        raise Blocked("jarvis_target_or_revision_not_verified")
    if (not re.fullmatch(r"[0-9]+-[0-9]+", run)
            or not re.fullmatch(r"[a-f0-9]{40}", sha)
            or not web.startswith("/") or not backups.startswith("/")
            or any("\n" in path for path in (web, backups))
            or not re.fullmatch(r"https://[a-zA-Z0-9.-]+", origin)):
        raise Blocked("deployment_configuration_missing_or_invalid")
    revision = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True,
        text=True, timeout=10, check=True,
    ).stdout.strip()
    if revision != sha:
        raise Blocked("source_revision_mismatch")
    with tempfile.TemporaryDirectory() as folder:
        directory = Path(folder)
        archive = directory / "payload.tar"
        digest = package(source, route, archive)
        evidence.update(source_commit=sha, payload_sha256=digest, backup_id=f"{route}-{run}")
        evidence["phase"] = "ssh_preflight"
        ssh = pinned_ssh(directory, env)
        script = Path(__file__).with_name("hostinger_transaction.sh").read_text()
        command = shlex.join(["bash", "-c", script, "pmoa", web, backups, route, origin, run, digest,
                              *ROUTES[route][1]])
        evidence["phase"] = "remote_result_unconfirmed"
        with archive.open("rb") as payload:
            remote = subprocess.run([*ssh, command], stdin=payload, capture_output=True, timeout=300)
    try:
        result = json.loads(remote.stdout)
        outcome, phase, backed_up = (
            result["outcome"], result["phase"], result["backup_verified"],
        )
        status, probe, failure_phase = result["http_status"], result["http_probe"], result["failure_phase"]
        if (outcome not in {"success", "rollback", "blocked", "rollback_failed"}
                or phase not in {"preflight", "backup", "stage", "activate", "http", "rollback"}
                or type(backed_up) is not bool
                or (status is not None and (type(status) is not int or not 100 <= status <= 599))
                or probe not in ("", *ROUTES[route][1])
                or failure_phase not in {"", "activate", "http"}
                or (outcome == "success" and (status != 200 or probe != ROUTES[route][1][-1]))
                or (outcome in {"success", "rollback"} and not backed_up)
                or (outcome == "success") != (remote.returncode == 0)):
            raise ValueError
    except (TypeError, UnicodeError, ValueError, KeyError) as error:
        raise Blocked("remote_result_unconfirmed") from error
    evidence.update(outcome=outcome, phase=phase, backup_verified=backed_up,
                    http_status=status, http_probe=probe or None, failure_phase=failure_phase or None)
    if outcome == "success":
        evidence["verified_probes"] = ROUTES[route][1]
        if route == "jarvis":
            evidence["verified_urls"] = [f"{origin}/jarvis/{path}" for path in ("", "styles.css", "app.js")]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gate", action="store_true")
    parser.add_argument("--initialize", action="store_true")
    parser.add_argument("--source", type=Path, default=Path("hostinger-source"))
    args = parser.parse_args()
    evidence = {
        "outcome": "blocked",
        "phase": "preflight",
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    try:
        route = check_request(os.environ.get("TARGET_ROUTE", ""), os.environ.get("CONFIRM_PRODUCTION", ""))
        evidence["target_route"] = route
        if args.gate:
            return 0
        if args.initialize:
            evidence["reason"] = "deployment_not_started"
        else:
            deploy(args.source, route, os.environ, evidence)
    except Blocked as error:
        evidence["reason"] = str(error)
    except (OSError, subprocess.SubprocessError, tarfile.TarError):
        evidence["reason"] = "operation_failed"
    EVIDENCE.write_text(json.dumps(evidence, indent=2) + "\n")
    print(f"PMOA Hostinger result: {evidence['outcome']} ({evidence['phase']})")
    return 0 if args.initialize or evidence["outcome"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
