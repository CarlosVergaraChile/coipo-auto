"""Exercise the Issue router, cockpit CLI and deployment transaction offline."""

import base64
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier, Event
import unittest
from unittest.mock import patch
import zlib

from pmoa.scripts import cockpit, hostinger_deploy, orchestrator


REPO = "example/coipo-auto"
ISSUE_NO = 17
ACTOR = {"type": "User", "id": 42, "login": "qa-reviewer"}
COMMIT = "a" * 40
ISSUE_URL = f"https://api.github.com/repos/{REPO}/issues/{ISSUE_NO}"


def task_spec(name, depends_on=(), *, needs_approval=False):
    return {
        "id": name,
        "title": name.capitalize(),
        "assigned_agent": f"worker-{name}",
        "depends_on": list(depends_on),
        "requires_approval": needs_approval,
        "acceptance_criteria": [{"path": f"{name}.txt", "contains": "QA PASS"}],
    }


class LocalGitHub:
    def __init__(self, specs, checkpoint=lambda state: None):
        self.issue = {
            "number": ISSUE_NO,
            "title": "Solicitud de aceptación PMOA",
            "body": "```pmoa\n" + json.dumps(specs) + "\n```",
        }
        self.comment = None
        self.history = []
        self.calls = []
        self.checkpoint = checkpoint

    def request(self, url, headers, method="GET", payload=None):
        self.calls.append((method, url))
        if (method, url) == ("GET", ISSUE_URL):
            return deepcopy(self.issue)
        if (method, url) == ("GET", f"{ISSUE_URL}/comments?per_page=100&page=1"):
            return [deepcopy(self.comment)] if self.comment else []
        if (method, url) == (
            "GET", f"https://api.github.com/repos/{REPO}/collaborators/{ACTOR['login']}/permission",
        ):
            return {"permission": "write", "user": ACTOR}
        if (method, url) == ("POST", f"{ISSUE_URL}/comments") and self.comment is None:
            self.comment = {"id": 125, "user": {"id": orchestrator.BOT_ID}, **payload}
        elif (method, url) == (
            "PATCH", f"https://api.github.com/repos/{REPO}/issues/comments/125",
        ) and self.comment is not None:
            self.comment.update(payload)
        else:
            raise AssertionError(f"Unexpected API request: {method} {url}")

        encoded = self.comment["body"].split("-->", 1)[0][len(orchestrator.MARKER):]
        state = json.loads(zlib.decompress(base64.b64decode(encoded)))
        self.history.append(state)
        self.checkpoint(state)
        return deepcopy(self.comment)


class AcceptanceTest(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name).resolve()
        self.state_dir = self.root / "pmoa/state"
        self.state_dir.mkdir(parents=True)
        self.state_path = self.state_dir / "tasks.json"
        self.state_path.write_text('{"tasks": [], "last_run_id": null}\n')
        self.evidence_dir = self.root / f"pmoa/evidence/issue-{ISSUE_NO}"
        self.evidence_dir.mkdir(parents=True)
        self.event_path = self.root / "event.json"

    def route(self, github, run_id, event=None):
        if event is None:
            event = {"inputs": {"issue_number": str(ISSUE_NO)}}
        self.event_path.write_text(json.dumps(event))
        env = {
            "GITHUB_EVENT_PATH": str(self.event_path), "GITHUB_REPOSITORY": REPO,
            "GITHUB_SHA": COMMIT, "GITHUB_RUN_ID": run_id,
            "GITHUB_ACTIONS": "true", "GH_TOKEN": "local-github-fixture",
        }
        with (patch.dict(os.environ, env, clear=True), patch.object(sys, "argv", ["orchestrator.py"]),
              patch.object(orchestrator.Path, "cwd", return_value=self.root),
              patch.object(orchestrator, "request_json", side_effect=github.request)):
            orchestrator.main()
        state = json.loads(self.state_path.read_text())
        self.assertEqual(state, github.history[-1])
        self.assertTrue(all(task["attempt_count"] <= 3 for task in state["tasks"]))
        return {task["id"]: task for task in state["tasks"]}

    def build_cockpit(self):
        summary = self.state_dir / "cockpit_summary.json"
        with patch.object(sys, "argv", [
            "cockpit.py", "--state", str(self.state_path), "--output", str(summary)
        ]):
            cockpit.main()
        return json.loads(summary.read_text())

    def test_project_from_parallel_evidence_through_approved_completion(self):
        both_workers = Barrier(2)
        locked = Event()
        release = Event()

        def publish(name, initial):
            both_workers.wait(timeout=5)
            (self.evidence_dir / f"{name}.txt").write_text(initial)

        def checkpoint(state):
            first = state["tasks"][0]
            if first["status"] == "locked" and first["attempt_count"] == 1:
                locked.set()
                if not release.wait(timeout=5):
                    raise AssertionError("The competing router did not release the lock test")

        github = LocalGitHub([
            task_spec("inventory"), task_spec("validation"),
            task_spec("release", ("inventory", "validation"), needs_approval=True),
        ], checkpoint)
        with ThreadPoolExecutor(max_workers=2) as workers:
            inventory = workers.submit(publish, "inventory", "QA PASS inventory")
            validation = workers.submit(publish, "validation", "QA FAIL validation")
            inventory.result(timeout=5)
            validation.result(timeout=5)
            router = workers.submit(self.route, github, "101", {
                "action": "opened", "issue": github.issue,
            })
            try:
                self.assertTrue(locked.wait(timeout=5))
                current = github.history[-1]["tasks"]
                self.assertEqual([(task["id"], task["depends_on"]) for task in current], [
                    ("inventory", []), ("validation", []), ("release", ["inventory", "validation"]),
                ])
                self.assertEqual(current[0]["status"], "locked")
                api_count = len(github.calls)
                stale_worker = orchestrator.IssueStore(REPO, ISSUE_NO, "local-github-fixture")
                with self.assertRaises(orchestrator.LockBusy):
                    orchestrator.run(self.root, stale_worker, f"{REPO}#{ISSUE_NO}",
                                     github.issue, COMMIT, "102")
                self.assertEqual(len(github.calls), api_count)
            finally:
                release.set()
            tasks = router.result(timeout=5)
        self.assertEqual(tasks["inventory"]["status"], "done")
        self.assertEqual(tasks["inventory"]["attempt_count"], 1)
        self.assertEqual(tasks["validation"]["status"], "pending")
        self.assertEqual(tasks["validation"]["attempt_count"], 1)
        self.assertEqual(tasks["validation"]["evidence"], [])
        self.assertEqual(tasks["release"]["attempt_count"], 0)
        blocked = self.build_cockpit()
        release_summary = next(item for item in blocked["active_tasks"] if item["id"] == "release")
        self.assertEqual(release_summary["blocked_by"], [{"id": "validation", "status": "pending"}])

        # The local worker corrects the failed output before the next dispatch.
        if tasks["validation"]["status"] == "pending" and tasks["validation"]["attempt_count"] == 1:
            (self.evidence_dir / "validation.txt").write_text("QA PASS corrected validation")
        report = b"QA PASS integrated release"
        (self.evidence_dir / "release.txt").write_bytes(report)
        tasks = self.route(github, "103")
        self.assertEqual(tasks["validation"]["attempt_count"], 2)
        self.assertEqual(tasks["validation"]["status"], "done")
        self.assertEqual(tasks["release"]["status"], "needs_approval")
        proof = [{
            "path": "release.txt", "criterion": 0, "commit": COMMIT,
            "sha256": hashlib.sha256(report).hexdigest(),
        }]
        self.assertEqual(tasks["release"]["evidence"], proof)
        pending = self.build_cockpit()
        self.assertEqual(pending["pending_approvals"], [{
            "id": "release", "project": f"{REPO}#{ISSUE_NO}",
            "requested_at": tasks["release"]["timestamps"]["updated_at"], "evidence": proof,
        }])
        self.assertEqual([item["id"] for item in pending["active_tasks"]], ["release"])
        self.assertEqual([item["id"] for item in pending["evidence"]], [
            "inventory", "validation", "release",
        ])

        finished = self.route(github, "104", {
            "action": "labeled", "issue": {**github.issue, "updated_at": orchestrator.now()},
            "label": {"name": "pmoa:approved"}, "sender": ACTOR,
        })
        self.assertEqual({key: item["status"] for key, item in finished.items()}, dict.fromkeys(tasks, "done"))
        self.assertEqual(finished["release"]["evidence"], proof)
        self.assertEqual(finished["release"]["approvals"][0]["actor_id"], ACTOR["id"])
        self.assertEqual(finished["release"]["approvals"][0]["decision"], "approved")
        self.assertIn("approved by `qa-reviewer`", github.comment["body"])
        closed = self.build_cockpit()
        self.assertEqual(closed["pending_approvals"], [])
        self.assertEqual(closed["active_tasks"], [])
        self.assertEqual(closed["last_run_id"], "104")

    def test_third_failure_escalates_without_a_fourth_attempt_or_releasing_dependencies(self):
        github = LocalGitHub([task_spec("broken"), task_spec("blocked", ("broken",))])
        (self.evidence_dir / "broken.txt").write_text("QA FAIL permanently")
        for attempt in range(1, 5):
            tasks = self.route(github, str(200 + attempt))
            self.assertEqual(tasks["broken"]["attempt_count"], min(attempt, 3))
            self.assertEqual(tasks["broken"]["status"], "pending" if attempt < 3 else "escalated")
            self.assertEqual(tasks["broken"]["evidence"], [])
            self.assertEqual(tasks["blocked"]["attempt_count"], 0)
        checkpoints = [state["tasks"][0] for state in github.history]
        self.assertEqual([task["attempt_count"] for task in checkpoints if task["status"] == "locked"], [1, 2, 3])
        self.assertIn("**escalated**", github.comment["body"])

    def test_finanzas_deploy_records_rollback_and_success_through_offline_transport(self):
        source = self.root / "source"
        webroot = self.root / "web"
        backups = self.root / "backups"
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        probes = hostinger_deploy.ROUTES["finanzas"][1]
        for probe in (*probes, "private-note.txt"):
            relative = Path("finanzas") / probe
            live = webroot / relative
            live.parent.mkdir(parents=True, exist_ok=True)
            live.write_text(f"old {probe}")
            if probe in probes:
                new = source / relative
                new.parent.mkdir(parents=True, exist_ok=True)
                new.write_text(f"new {probe}")

        def git(*args):
            return subprocess.run(["git", "-C", str(source), *args],
                                  check=True, capture_output=True, text=True, timeout=10).stdout.strip()

        git("init", "-q", "--initial-branch=feat/pmoa-v1-core")
        git("add", "finanzas")
        git("-c", "user.name=QA", "-c", "user.email=qa@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-qm", "Offline fixture")
        revision = git("rev-parse", "HEAD")
        fingerprint = "SHA256:" + "A" * 43
        self.executable(fake_bin / "ssh-keyscan", "print('fixture.invalid ssh-ed25519 TEST')")
        self.executable(fake_bin / "ssh-keygen", f"print('256 {fingerprint} fixture (ED25519)')")
        self.executable(fake_bin / "ssh", """import os
import shlex
import stat
import sys
assert 'StrictHostKeyChecking=yes' in sys.argv
assert sys.argv[-2] == 'fixture@fixture.invalid'
identity = sys.argv[sys.argv.index('-i') + 1]
assert stat.S_IMODE(os.stat(identity).st_mode) == 0o600
command = shlex.split(sys.argv[-1])
assert command[0] == 'bash'
os.execvp(command[0], command)
""")
        self.executable(fake_bin / "curl", """import os
from pathlib import Path
import sys
from urllib.parse import urlsplit
url = urlsplit(sys.argv[-1])
assert url.hostname == 'fixture.invalid'
probe = url.path.removeprefix('/')
backup_root = Path(os.environ['HOSTINGER_BACKUP_ROOT'])
backup = backup_root / f"finanzas-{os.environ['GITHUB_RUN_ID']}-1" / 'before'
assert (backup / 'private-note.txt').read_text() == 'old private-note.txt'
assert (backup / probe.removeprefix('finanzas/')).read_text().startswith('old ')
with Path(os.environ['HTTP_TRACE']).open('a') as trace:
    print(probe, file=trace)
if os.environ['FAIL_HTTP'] == 'true' and probe == 'finanzas/equifax/index.html':
    print('503', end='')
else:
    current = Path(os.environ['HOSTINGER_WEBROOT']) / probe
    body = Path(sys.argv[sys.argv.index('--output') + 1])
    body.write_bytes(current.read_bytes())
    print('200', end='')
""")

        trace = self.root / "http-trace"
        evidence_file = self.state_dir / "hostinger_deploy_evidence.json"
        env = {
            "PATH": f"{fake_bin}:{os.defpath}", "TARGET_ROUTE": "finanzas/", "CONFIRM_PRODUCTION": "true",
            "GITHUB_RUN_ATTEMPT": "1", "HOSTINGER_SOURCE_SHA": revision,
            "HOSTINGER_HOST": "fixture.invalid", "HOSTINGER_USER": "fixture", "HOSTINGER_PORT": "22",
            "HOSTINGER_WEBROOT": str(webroot), "HOSTINGER_BACKUP_ROOT": str(backups),
            "HOSTINGER_ORIGIN": "https://fixture.invalid", "HOSTINGER_FINGERPRINT": fingerprint,
            "HOSTINGER_SSH_KEY": "OFFLINE_PRIVATE_FIXTURE", "HTTP_TRACE": str(trace),
        }
        cli = [sys.executable, str(Path(hostinger_deploy.__file__).resolve()), "--source", str(source)]
        for run_id, fail in (("301", True), ("302", False)):
            with self.subTest(fail_http=fail):
                trace.write_text("")
                result = subprocess.run(
                    cli, cwd=self.root, env={**env, "GITHUB_RUN_ID": run_id, "FAIL_HTTP": str(fail).lower()},
                    capture_output=True, text=True, timeout=20,
                )
                self.assertTrue(evidence_file.is_file(), result.stdout + result.stderr)
                raw = evidence_file.read_text()
                evidence = json.loads(raw)
                self.assertEqual(result.returncode, 1 if fail else 0, result.stdout + result.stderr + raw)
                self.assertEqual(evidence["outcome"], "rollback" if fail else "success")
                self.assertEqual(evidence["http_status"], 503 if fail else 200)
                self.assertEqual(evidence["source_commit"], revision)
                self.assertEqual(evidence["target_route"], "finanzas")
                self.assertTrue(evidence["backup_verified"])
                self.assertRegex(evidence["payload_sha256"], r"^[a-f0-9]{64}$")
                self.assertNotIn(env["HOSTINGER_SSH_KEY"], raw + result.stdout + result.stderr)
                self.assertEqual(trace.read_text().splitlines(), [f"finanzas/{probe}" for probe in probes])
                if fail:
                    self.assertEqual(evidence["failure_phase"], "http")
                else:
                    self.assertEqual(evidence["verified_probes"], list(probes))
                backup = backups / evidence["backup_id"] / "before"
                for probe in probes:
                    self.assertEqual((backup / probe).read_text(), f"old {probe}")
                    self.assertEqual((webroot / "finanzas" / probe).read_text(),
                                     f"{'old' if fail else 'new'} {probe}")
                self.assertEqual((webroot / "finanzas/private-note.txt").read_text(), "old private-note.txt")

    @staticmethod
    def executable(path, script):
        path.write_text(f"#!{sys.executable}\n{script}\n")
        path.chmod(0o755)


if __name__ == "__main__":
    unittest.main()
