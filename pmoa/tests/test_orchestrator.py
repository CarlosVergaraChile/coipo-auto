import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from pmoa.scripts import orchestrator as pmoa


class OrchestratorTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.state_path = self.root / "pmoa/state/tasks.json"
        self.state_path.parent.mkdir(parents=True)
        self.evidence = self.root / "pmoa/evidence/issue-17"
        self.evidence.mkdir(parents=True)
        self.issue = {"number": 17, "title": "Entrega", "body": "- Preparar\n- Revisar"}
        self.project = "owner/repo#17"
        self.commit = "a" * 40
        self.states = []
        self.state = {"tasks": pmoa.plan_tasks(self.issue, self.project), "last_run_id": None}

    def record(self, state):
        self.states.append(copy.deepcopy(state))

    def process(self, run_id):
        pmoa.process_tasks(self.state, self.record, self.evidence, self.commit, run_id)

    def test_exclusive_lock_blocks_duplicate_before_loading_state(self):
        store = Mock()
        with pmoa.exclusive_lock(self.state_path):
            with self.assertRaises(pmoa.LockBusy):
                pmoa.run(self.root, store, self.project, self.issue, self.commit, "1")
        store.load.assert_not_called()
        store.save.assert_not_called()
        with pmoa.exclusive_lock(self.state_path):
            pass

    def test_dependencies_block_until_parent_has_verified_evidence(self):
        second = self.evidence / "task-2.txt"
        second.write_text("review")
        self.process("1")
        parent, child = self.state["tasks"]
        self.assertEqual(parent["attempt_count"], 1)
        self.assertEqual(child["attempt_count"], 0)
        self.assertEqual(child["depends_on"], [parent["id"]])

        (self.evidence / "task-1.txt").write_text("delivery")
        self.process("2")
        self.assertEqual([parent["status"], child["status"]], ["done", "done"])

    def test_three_failed_attempts_escalate_and_replaying_run_does_not_retry(self):
        for run in ("1", "1", "2", "1", "3", "4"):
            self.process(run)
        task = self.state["tasks"][0]
        self.assertEqual(task["attempt_count"], 3)
        self.assertEqual(task["attempt_run_ids"], ["1", "2", "3"])
        self.assertEqual(task["status"], "escalated")
        self.assertEqual(self.state["tasks"][1]["attempt_count"], 0)
        self.assertEqual(sum(
            snapshot["tasks"][0]["status"] == "running" for snapshot in self.states
        ), 3)

    def test_all_evidence_criteria_must_pass_before_done(self):
        task = self.state["tasks"][0]
        task["acceptance_criteria"] = [
            {"path": "task-1.txt", "contains": "approved"},
            {"path": "report.txt", "contains": "passed"},
        ]
        delivery = self.evidence / "task-1.txt"
        report = self.evidence / "report.txt"
        delivery.write_text("approved")
        report.write_text("failed")
        self.process("1")
        self.assertEqual(task["status"], "pending")
        self.assertEqual(task["evidence"], [])

        report.write_text("passed")
        self.process("2")
        self.assertEqual(task["status"], "done")
        self.assertEqual(task["evidence"], [
            {"criterion": 0, "path": "task-1.txt",
             "sha256": hashlib.sha256(b"approved").hexdigest(), "commit": self.commit},
            {"criterion": 1, "path": "report.txt",
             "sha256": hashlib.sha256(b"passed").hexdigest(), "commit": self.commit},
        ])
        self.assertEqual(
            [snapshot["tasks"][0]["status"] for snapshot in self.states[:4]],
            ["locked", "running", "auditing", "pending"],
        )

    def test_symlink_and_empty_evidence_do_not_pass(self):
        target = self.root / "external.txt"
        target.write_text("external")
        path = self.evidence / "task-1.txt"
        path.symlink_to(target)
        self.process("1")
        path.unlink()
        path.write_text("  \n")
        self.process("2")
        self.assertEqual(self.state["tasks"][0]["evidence"], [])
        self.assertEqual(self.state["tasks"][0]["status"], "pending")

    def test_interrupted_third_attempt_escalates(self):
        task = self.state["tasks"][0]
        task.update(status="running", attempt_count=3, attempt_run_ids=["1", "2", "3"])
        self.process("4")
        self.assertEqual(task["status"], "escalated")
        self.assertEqual(task["attempt_count"], 3)

    def test_structured_plan_rejects_cycles_and_unknown_dependencies(self):
        def spec(task_id, dependencies):
            return {
                "id": task_id, "title": task_id, "depends_on": dependencies,
                "assigned_agent": "reviewer", "acceptance_criteria": [{"path": "report.txt"}],
            }

        for specs in ([spec("a", ["b"]), spec("b", ["a"])], [spec("a", ["missing"])]):
            with self.subTest(specs=specs):
                self.issue["body"] = "```pmoa\n" + json.dumps(specs) + "\n```"
                with self.assertRaises(ValueError):
                    pmoa.plan_tasks(self.issue, self.project)

    @patch.object(pmoa, "request_json")
    def test_issue_state_survives_new_runner_and_ignores_untrusted_comments(self, request):
        comments = [{"id": 2, "user": {"id": 122}, "body": pmoa.MARKER + "fake-->"}]

        def github(url, headers, method="GET", payload=None):
            if method == "GET":
                return copy.deepcopy(comments)
            if method == "POST":
                comments.append({"id": 3, "user": {"id": pmoa.BOT_ID}, **payload})
                return comments[-1]
            self.assertTrue(url.endswith("/issues/comments/3"))
            comments[-1].update(payload)
            return comments[-1]

        request.side_effect = github
        for run_id in ("1", "2"):
            store = pmoa.IssueStore("owner/repo", 17, "test-token")
            pmoa.run(self.root, store, self.project, self.issue, self.commit, run_id)
            state = json.loads(self.state_path.read_text())
            self.assertEqual(state["tasks"][0]["attempt_count"], int(run_id))
            self.state_path.unlink()
        self.assertEqual(len(comments), 2)
        self.assertIn("attempts 2/3", comments[-1]["body"])


if __name__ == "__main__":
    unittest.main()
