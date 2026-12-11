import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pmoa.scripts import hostinger_deploy as deploy


class JarvisDeployTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.webroot = self.home / "domains/carlosvergaradelrio.online/public_html"
        self.webroot.mkdir(parents=True)
        self.backups = self.home / ".pmoa-backups/jarvis"
        self.source = self.home / "source"
        self.files = deploy.ROUTES["jarvis"][1]
        self.payload = self.home / "jarvis.tar"
        for name in self.files:
            path = self.source / "jarvis" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"new {name}")
        self.digest = deploy.package(self.source, "jarvis", self.payload)
        (self.webroot / "healtheye").mkdir()
        (self.webroot / "healtheye/index.html").write_text("HealthEye")
        (self.webroot / "index.html").write_text("Home")
        self.live = self.webroot / "jarvis"
        self.live.mkdir()
        (self.live / "old.html").write_text("Previous JARVIS")
        self.bin = self.home / "bin"
        self.bin.mkdir()
        curl = self.bin / "curl"
        curl.write_text(r'''#!/usr/bin/env bash
set -eu
while [[ "$1" != --output ]]; do shift; done
output=$2
url=${!#}
path=${url#https://carlosvergaradelrio.online/}
path=${path%%\?*}
printf '%s\n' "$path" >> "$TEST_REQUESTS"
[[ "$path" != jarvis/ ]] || path=jarvis/index.html
if [[ "$path" == "$TEST_FAILURE" ]]; then
    printf 503
else
    cp -- "$TEST_WEB/$path" "$output"
    printf 200
fi
''')
        curl.chmod(0o755)

    def run_transaction(self, *, failure="", origin=deploy.JARVIS_ORIGIN, webroot=None):
        script = Path(deploy.__file__).with_name("hostinger_transaction.sh")
        env = {"PATH": f"{self.bin}:{os.defpath}", "HOME": str(self.home),
               "TEST_WEB": str(self.webroot), "TEST_REQUESTS": str(self.home / "requests"),
               "TEST_FAILURE": failure}
        with self.payload.open("rb") as payload:
            result = subprocess.run([
                "bash", str(script), str(webroot or self.webroot), str(self.backups),
                "jarvis", origin, "10-1", self.digest, *self.files,
            ], stdin=payload, capture_output=True, env=env, timeout=15)
        self.assertTrue(result.stdout, result.stderr.decode())
        self.assertEqual((self.webroot / "healtheye/index.html").read_text(), "HealthEye")
        self.assertEqual((self.webroot / "index.html").read_text(), "Home")
        return result.returncode, json.loads(result.stdout)

    def test_only_validated_jarvis_files_are_packaged(self):
        (self.source / "jarvis/extra.txt").write_text("fixture")
        with self.assertRaisesRegex(deploy.Blocked, "unexpected_jarvis_payload"):
            deploy.package(self.source, "jarvis", self.payload)

    def test_jarvis_deploy_rejects_other_revisions_and_destinations(self):
        environment = {
            "GITHUB_REPOSITORY": "CarlosVergaraChile/coipo-auto", "GITHUB_REF": "refs/heads/main",
            "GITHUB_SHA": "a" * 40, "HOSTINGER_SOURCE_SHA": "a" * 40,
            "HOSTINGER_ORIGIN": deploy.JARVIS_ORIGIN, "HOSTINGER_WEBROOT": str(self.webroot),
        }
        for key, value in (
            ("GITHUB_REPOSITORY", "example/other"), ("GITHUB_REF", "refs/heads/work"),
            ("HOSTINGER_SOURCE_SHA", "b" * 40), ("HOSTINGER_ORIGIN", "https://example.com"),
            ("HOSTINGER_WEBROOT", str(self.home)),
        ):
            with self.subTest(key=key), patch.object(deploy, "pinned_ssh") as ssh:
                with self.assertRaisesRegex(deploy.Blocked, "jarvis_target_or_revision_not_verified"):
                    deploy.deploy(self.source, "jarvis", {**environment, key: value}, {})
                ssh.assert_not_called()

    def test_success_verifies_real_route_and_assets_and_preserves_private_backup(self):
        code, result = self.run_transaction()
        self.assertEqual(code, 0)
        self.assertEqual(result["outcome"], "success")
        self.assertTrue(result["backup_verified"])
        self.assertEqual(set(path.name for path in self.live.iterdir()), set(self.files))
        self.assertEqual((self.backups / "jarvis-10-1/before/old.html").read_text(), "Previous JARVIS")
        self.assertEqual((self.home / "requests").read_text().splitlines(),
                         ["jarvis/", "jarvis/styles.css", "jarvis/app.js"])

    def test_failed_asset_probe_restores_original_jarvis(self):
        code, result = self.run_transaction(failure="jarvis/app.js")
        self.assertNotEqual(code, 0)
        self.assertEqual(result["outcome"], "rollback")
        self.assertEqual(result["http_status"], 503)
        self.assertEqual(result["http_probe"], "app.js")
        self.assertEqual([path.name for path in self.live.iterdir()], ["old.html"])
        self.assertEqual((self.live / "old.html").read_text(), "Previous JARVIS")

    def test_wrong_domain_or_ssh_webroot_blocks_before_backup(self):
        for change in ({"origin": "https://example.com"}, {"webroot": self.home}):
            with self.subTest(change=change):
                code, result = self.run_transaction(**change)
                self.assertNotEqual(code, 0)
                self.assertEqual(result["phase"], "preflight")
                self.assertFalse(self.backups.exists())
                self.assertEqual((self.live / "old.html").read_text(), "Previous JARVIS")
