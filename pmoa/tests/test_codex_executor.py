import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from pmoa.scripts import codex_executor as executor


class ExecutionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.state = self.root / "state"
        executor.git(self.repo, "init", "-q")
        executor.git(self.repo, "config", "user.name", "PMOA QA")
        executor.git(self.repo, "config", "user.email", "pmoa@example.invalid")
        (self.repo / "README.md").write_text("base\n")
        executor.git(self.repo, "add", ".")
        executor.git(self.repo, "commit", "-qm", "base")
        self.base = executor.git(self.repo, "rev-parse", "HEAD")

    def test_authorization_binds_issue_actor_and_snapshot(self):
        login, actor_id = executor.CARLOS
        issue = {"title": "Construir un recurso", "body": "", "state": "open"}
        approval = {"scope": issue["title"], "intents": ["build"], "issue": 53,
                    "actor": login, "actor_id": actor_id,
                    "issue_sha256": executor.issue_scope_digest(issue),
                    "permitted_operations": ["repository_worktree", "tests", "review_handoff"]}
        with (patch.object(executor, "load_interview", return_value=(1, {
            "phase": "execution_authorized", "execution_authorization": approval,
        })), patch.object(executor, "api_json", return_value=issue)):
            self.assertEqual(executor.authorize(53, {"GITHUB_TOKEN": "test"}), approval)
            with self.assertRaises(executor.Blocked):
                executor.authorize(54, {})
            issue["body"] = "edited"
            with self.assertRaises(executor.Blocked):
                executor.authorize(53, {"GITHUB_TOKEN": "test"})
            approval["actor_id"] += 1
            with self.assertRaises(executor.Blocked):
                executor.authorize(53, {})

    def test_receive_execute_recover_and_prepare_review(self):
        fake_bin = self.root / "bin"
        fake_bin.mkdir()
        fake = fake_bin / "codex"
        fake.write_text("""#!/usr/bin/env python3
import json
import os
from pathlib import Path
import sys
assert 'GH_TOKEN' not in os.environ
assert 'OPENAI_API_KEY' not in os.environ
if sys.argv[1:3] == ['login', 'status']:
    print('Logged in using ChatGPT', file=sys.stderr)
else:
    assert '--sandbox' in sys.argv and 'workspace-write' in sys.argv
    assert 'Construir portada' in sys.stdin.read()
    Path('index.html').write_text('<h1>JARVIS</h1>\\n')
    print(json.dumps({'type': 'thread.started', 'thread_id': 'test-agent'}))
    print(json.dumps({'type': 'turn.completed'}))
""")
        fake.chmod(0o700)
        env = {"PATH": f"{fake_bin}:{os.defpath}", "GH_TOKEN": "private", "OPENAI_API_KEY": "private"}
        params = (self.repo, self.state, 53, self.base, {"index.html"}, {"scope": "Construir portada"}, env)
        with patch.object(executor, "execute_codex", side_effect=subprocess.TimeoutExpired("codex", 1)):
            with self.assertRaises(executor.Blocked):
                executor.execute(*params)
        with self.assertRaises(executor.Blocked):
            executor.execute(*params)
        record = executor.execute(*params, retry=True)
        self.assertEqual(record["attempt"], 2)
        self.assertEqual(record["status"], "prepared")
        self.assertEqual(record["codex_thread"], "test-agent")
        with patch.object(executor, "execute_codex", side_effect=AssertionError("duplicate")):
            self.assertEqual(executor.execute(*params), record)
        worktree = Path(record["workspace"])
        self.assertEqual(executor.git(worktree, "show", "HEAD:index.html"), "<h1>JARVIS</h1>")
        self.assertEqual(executor.git(self.repo, "rev-parse", "HEAD"), self.base)

    def test_blocks_out_of_scope_and_symlinks(self):
        for path in (".github/workflows/check.yml", "../escape", "client/key.pem"):
            with self.subTest(path=path), self.assertRaises(executor.Blocked):
                executor.approved_paths([path])
        (self.repo / "index.html").symlink_to("README.md")
        with self.assertRaises(executor.Blocked):
            executor.verify_and_commit(self.repo, self.base, {"index.html"}, 53)


if __name__ == "__main__":
    unittest.main()
