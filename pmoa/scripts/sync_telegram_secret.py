"""Safely transfer or rotate COIPO_JARVIS_bot token into GCP Secret Manager without printing secrets."""

import argparse
import getpass
import json
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from urllib.request import Request, urlopen

DEFAULT_PROJECT = "lithe-catbird-498815-t0"
DEFAULT_BOT_SECRET = "jarvis-telegram-bot-token"
DEFAULT_WEBHOOK_SECRET = "jarvis-telegram-webhook-secret"
DEFAULT_SA = "serviceAccount:1017432410994-compute@developer.gserviceaccount.com"
TOKEN_RE = re.compile(r"\b(\d{7,12}:[A-Za-z0-9_-]{30,80})\b")


def _gcloud_cmd():
    return shutil.which("gcloud.cmd") or shutil.which("gcloud.ps1") or shutil.which("gcloud")


def _run_gcloud(gcloud_bin, args, input_text=None):
    if gcloud_bin and gcloud_bin.lower().endswith(".ps1"):
        q = '"'
        cmd = ["powershell.exe", "-NoProfile", "-Command", f"& {q}{gcloud_bin}{q} " + " ".join(args)]
    else:
        cmd = [gcloud_bin or "gcloud", *args]
    return subprocess.run(cmd, input=input_text, text=True, capture_output=True)


def extract_bot_token(raw_text: str) -> str:
    m = TOKEN_RE.search(raw_text or "")
    if not m:
        raise ValueError("No valid Telegram BotFather token found")
    return m.group(1)


def verify_bot_token(token: str, transport=urlopen) -> dict:
    req = Request(f"https://api.telegram.org/bot{token}/getMe", method="GET")
    with transport(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if not data.get("ok") or not isinstance(data.get("result"), dict):
        raise RuntimeError("Telegram getMe verification failed")
    res = data["result"]
    return {
        "bot_id": res.get("id"),
        "username": res.get("username"),
        "first_name": res.get("first_name"),
    }


def _read_token_from_drive(file_id: str) -> str:
    gdrive = shutil.which("gdrive") or shutil.which("gdrive.exe")
    if not gdrive:
        raise RuntimeError("gdrive CLI not installed")
    with tempfile.TemporaryDirectory(prefix="tg_drive_") as tmpdir:
        tmp_path = Path(tmpdir) / "token.txt"
        try:
            proc = subprocess.run(
                [gdrive, "readonly", "download", file_id, "--out", str(tmp_path)],
                capture_output=True,
                text=True,
                timeout=30,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"gdrive download failed: {proc.stderr.strip()}")
            return extract_bot_token(tmp_path.read_text(encoding="utf-8", errors="replace"))
        finally:
            if tmp_path.exists():
                tmp_path.write_text("0" * 128, encoding="utf-8")
                tmp_path.unlink()


def push_secret(project: str, secret_name: str, secret_value: str, service_account: str):
    gcloud_bin = _gcloud_cmd()
    if not gcloud_bin:
        raise RuntimeError("gcloud CLI not found")
    desc = _run_gcloud(gcloud_bin, ["secrets", "describe", secret_name, f"--project={project}", "--quiet"])
    if desc.returncode != 0:
        cr = _run_gcloud(
            gcloud_bin,
            ["secrets", "create", secret_name, f"--project={project}", "--replication-policy=automatic", "--quiet"],
        )
        if cr.returncode != 0:
            raise RuntimeError(f"Failed creating secret {secret_name}: {cr.stderr}")
    ver = _run_gcloud(
        gcloud_bin,
        ["secrets", "versions", "add", secret_name, f"--project={project}", "--data-file=-", "--quiet"],
        input_text=secret_value,
    )
    if ver.returncode != 0:
        raise RuntimeError(f"Failed adding secret version for {secret_name}: {ver.stderr}")
    if service_account:
        iam = _run_gcloud(
            gcloud_bin,
            [
                "secrets",
                "add-iam-policy-binding",
                secret_name,
                f"--project={project}",
                f"--member={service_account}",
                "--role=roles/secretmanager.secretAccessor",
                "--quiet",
            ],
        )
        if iam.returncode != 0:
            raise RuntimeError(f"Failed IAM bind on {secret_name}: {iam.stderr}")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Safe zero-exposure Telegram secret sync to Secret Manager")
    parser.add_argument("--project", default=DEFAULT_PROJECT)
    parser.add_argument("--secret-name", default=DEFAULT_BOT_SECRET)
    parser.add_argument("--webhook-secret-name", default=DEFAULT_WEBHOOK_SECRET)
    parser.add_argument("--service-account", default=DEFAULT_SA)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--drive-file-id", help="Private Google Drive file ID containing rotated token")
    src.add_argument("--prompt", action="store_true", help="Prompt interactively without echo")
    src.add_argument("--stdin", action="store_true", help="Read token from stdin")
    parser.add_argument("--rotate-webhook-secret", action="store_true")
    args = parser.parse_args(argv)

    if args.drive_file_id:
        token = _read_token_from_drive(args.drive_file_id)
    elif args.stdin:
        token = extract_bot_token(sys.stdin.read())
    else:
        token = extract_bot_token(getpass.getpass("Telegram Bot Token (hidden): "))

    meta = verify_bot_token(token)
    push_secret(args.project, args.secret_name, token, args.service_account)
    synced = [args.secret_name]
    if args.rotate_webhook_secret:
        push_secret(args.project, args.webhook_secret_name, secrets.token_urlsafe(32), args.service_account)
        synced.append(args.webhook_secret_name)

    print(json.dumps({"ok": True, "bot": meta, "project": args.project, "secrets_updated": synced}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
