import json
import os
from pathlib import Path
import subprocess
import tarfile
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from pmoa.scripts import hostinger_deploy as deploy


class HostingerDeployTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.web = self.root / "public"
        self.web.mkdir()
        self.backups = self.root / "backups"
        self.source = self.root / "source"
        self.route = "finanzas"
        self.probes = deploy.ROUTES[self.route][1]
        for probe in self.probes:
            path = self.source / self.route / probe
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"new {probe}")
        self.tar = self.root / "package.tar"
        self.digest = deploy.package(self.source, self.route, self.tar)
        self.live = self.web / self.route
        self.live.mkdir()
        (self.live / "original.txt").write_text("original")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        curl = self.bin / "curl"
        curl.write_text(r"""#!/usr/bin/env bash
set -eu
while [[ "$1" != --output ]]; do shift; done
output=$2
url=${!#}
path=${url#https://example.test/}
path=${path%%\?*}
case "$TEST_HTTP" in
    fail) printf 503; exit 0 ;;
    wrong) printf stale > "$output" ;;
    ok) cp "$TEST_WEB/$path" "$output" ;;
esac
printf 200
""")
        curl.chmod(0o755)

    def transaction(self, http, digest=None, backups=None):
        script = Path(deploy.__file__).with_name("hostinger_transaction.sh")
        env = {**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}",
               "TEST_WEB": str(self.web), "TEST_HTTP": http}
        with self.tar.open("rb") as payload:
            result = subprocess.run([
                "bash", str(script), str(self.web), str(backups or self.backups), self.route,
                "https://example.test", "10-1", digest or self.digest, *self.probes,
            ], stdin=payload, capture_output=True, env=env, timeout=15)
        self.assertTrue(result.stdout, result.stderr.decode())
        return result.returncode, json.loads(result.stdout)

    def test_confirmation_and_route_are_required(self):
        self.assertEqual(deploy.check_request("finanzas/", "true"), "finanzas")
        self.assertEqual(deploy.check_request("portfolio/", "true"), "portfolio")
        for route, confirmed in [("finanzas/", "false"), ("../finanzas", "true"), ("/", "true")]:
            with self.subTest(route=route, confirmed=confirmed), self.assertRaises(deploy.Blocked):
                deploy.check_request(route, confirmed)

    def test_portfolio_packages_the_static_index(self):
        source = self.root / "portfolio-source"
        portfolio = source / "portfolio"
        portfolio.mkdir(parents=True)
        (portfolio / "index.html").write_text("<!doctype html><title>IDG</title>")
        archive = self.root / "portfolio.tar"

        deploy.package(source, "portfolio", archive)

        with tarfile.open(archive) as package:
            self.assertEqual(package.getnames(), ["index.html"])
            self.assertEqual(package.extractfile("index.html").read(), b"<!doctype html><title>IDG</title>")

    def test_portfolio_route_is_activated_and_verified(self):
        self.route = "portfolio"
        self.probes = deploy.ROUTES[self.route][1]
        portfolio = self.source / self.route
        portfolio.mkdir(parents=True)
        (portfolio / "index.html").write_text("<!doctype html><title>IDG</title>")
        self.tar = self.root / "portfolio.tar"
        self.digest = deploy.package(self.source, self.route, self.tar)
        self.live = self.web / self.route

        code, result = self.transaction("ok")

        self.assertEqual(code, 0)
        self.assertEqual(result["outcome"], "success")
        self.assertEqual(result["http_probe"], "index.html")
        self.assertEqual((self.live / "index.html").read_text(), "<!doctype html><title>IDG</title>")

    def test_success_keeps_verified_backup_and_existing_files(self):
        existing = self.live / "novis/retained.txt"
        existing.parent.mkdir()
        existing.write_text("keep")
        code, result = self.transaction("ok")
        self.assertEqual(code, 0)
        self.assertEqual(result, {
            "outcome": "success", "phase": "http", "backup_verified": True,
            "http_status": 200, "http_probe": self.probes[-1], "failure_phase": "",
        })
        self.assertEqual((self.backups / "finanzas-10-1/before/original.txt").read_text(), "original")
        self.assertEqual((self.live / "original.txt").read_text(), "original")
        self.assertEqual(existing.read_text(), "keep")
        for probe in self.probes:
            self.assertEqual((self.live / probe).read_text(), f"new {probe}")

    def test_http_503_rolls_back_and_retains_backup(self):
        code, result = self.transaction("fail")
        self.assertNotEqual(code, 0)
        self.assertEqual(result, {
            "outcome": "rollback", "phase": "rollback", "backup_verified": True,
            "http_status": 503, "http_probe": self.probes[0], "failure_phase": "http",
        })
        self.assertEqual(list(self.live.iterdir()), [self.live / "original.txt"])
        self.assertEqual((self.backups / "finanzas-10-1/before/original.txt").read_text(), "original")

    def test_http_200_with_wrong_body_restores_previously_absent_route(self):
        (self.live / "original.txt").unlink()
        self.live.rmdir()
        code, result = self.transaction("wrong")
        self.assertNotEqual(code, 0)
        self.assertEqual(result["outcome"], "rollback")
        self.assertFalse(self.live.exists())
        self.assertTrue((self.backups / "finanzas-10-1/absent").is_file())

    def test_backup_failure_blocks_before_mutating_live_route(self):
        # Backup roots inside the webroot may expose retained files to HTTP.
        code, result = self.transaction("ok", backups=self.web / "bad")
        self.assertNotEqual(code, 0)
        self.assertEqual(result, {
            "outcome": "blocked", "phase": "preflight", "backup_verified": False,
            "http_status": None, "http_probe": "", "failure_phase": "",
        })
        self.assertEqual(list(self.live.iterdir()), [self.live / "original.txt"])

    def test_bad_payload_digest_is_blocked_after_backup_before_activation(self):
        code, result = self.transaction("ok", digest="0" * 64)
        self.assertNotEqual(code, 0)
        self.assertEqual(result, {
            "outcome": "blocked", "phase": "stage", "backup_verified": True,
            "http_status": None, "http_probe": "", "failure_phase": "",
        })
        self.assertEqual(list(self.live.iterdir()), [self.live / "original.txt"])

    def test_gate_records_block_without_starting_deploy(self):
        evidence = self.root / "evidence.json"
        with (patch.object(deploy, "EVIDENCE", evidence),
              patch.object(deploy, "deploy") as start,
              patch.dict(os.environ, {"TARGET_ROUTE": self.route, "CONFIRM_PRODUCTION": "false"}),
              patch("sys.argv", ["hostinger_deploy.py", "--gate"])):
            self.assertEqual(deploy.main(), 1)
        start.assert_not_called()
        result = json.loads(evidence.read_text())
        self.assertEqual(result["outcome"], "blocked")
        self.assertEqual(result["reason"], "production_not_confirmed")

    @patch.object(deploy.subprocess, "run")
    def test_fingerprint_mismatch_blocks_before_creating_identity(self, run):
        expected = "SHA256:" + "A" * 43
        run.side_effect = [Mock(stdout=b"ssh key"), Mock(stdout="256 SHA256:different server")]
        with self.assertRaisesRegex(deploy.Blocked, "ssh_fingerprint_mismatch"):
            deploy.pinned_ssh(self.root, {
                "HOSTINGER_HOST": "host.test", "HOSTINGER_PORT": "65002", "HOSTINGER_USER": "user",
                "HOSTINGER_FINGERPRINT": expected, "HOSTINGER_SSH_KEY": "fixture",
            })
        self.assertFalse((self.root / "deploy-key").exists())
