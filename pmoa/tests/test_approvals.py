import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from pmoa.scripts import approvals, orchestrator


class ApprovalsTest(unittest.TestCase):
    def setUp(self):
        spec = [{
            "id": "audit", "title": "Audit", "assigned_agent": "reviewer",
            "depends_on": [], "requires_approval": True,
            "acceptance_criteria": [{"path": "audit.txt", "contains": "verified"}],
        }]
        self.issue = {
            "number": 1, "title": "Audit",
            "body": "```pmoa\n" + json.dumps(spec) + "\n```",
        }
        self.task = orchestrator.plan_tasks(self.issue, "repo#1")[0]
        self.state = {"tasks": [self.task], "last_run_id": None}
        self.actor = {"type": "User", "login": "reviewer", "id": 123}
        self.when = "2026-12-04T10:00:00+00:00"
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.evidence = self.root / "pmoa/evidence/issue-1"
        self.evidence.mkdir(parents=True)
        (self.root / "pmoa/state").mkdir()
        (self.evidence / "audit.txt").write_text("verified")

    def audit(self, run="1"):
        orchestrator.process_tasks(self.state, Mock(), self.evidence, "a" * 40, run)

    def decide(self, label, role="write", run="2"):
        return approvals.apply_label(self.state, label, self.actor, role, run, self.when)

    def test_approval_requires_verified_evidence_and_records_actor(self):
        self.assertFalse(self.decide("pmoa:approved"))
        self.audit()
        self.assertEqual(self.task["status"], "needs_approval")
        self.assertFalse(self.decide("pmoa:approved", role="read"))
        self.assertTrue(self.decide("pmoa:approved"))
        self.assertEqual(self.task["status"], "done")
        self.assertEqual(self.state["last_run_id"], "2")
        self.assertEqual(self.task["approvals"], [{
            "decision": "approved", "actor": "reviewer", "actor_id": 123,
            "attempt": 1, "run_id": "2", "at": self.when,
        }])
        self.assertTrue(self.task["evidence"])

    def test_rejection_reopens_and_escalates_at_third_attempt(self):
        for attempt in range(1, 4):
            self.audit(str(attempt * 2 - 1))
            self.assertEqual(self.task["status"], "needs_approval")
            self.assertTrue(self.decide("pmoa:rejected", run=str(attempt * 2)))
            self.assertEqual(self.task["status"], "escalated" if attempt == 3 else "pending")
            self.assertEqual(self.task["evidence"], [])
        self.audit("7")
        self.assertEqual(self.task["attempt_count"], 3)

    def test_replayed_label_cannot_approve_new_evidence(self):
        self.audit("1")
        self.assertTrue(self.decide("pmoa:rejected", run="2"))
        self.audit("3")
        self.assertFalse(self.decide("pmoa:rejected", run="2"))
        self.assertEqual(self.task["status"], "needs_approval")

    def test_label_older_than_approval_request_is_ignored(self):
        self.audit()
        timestamp = "2020-01-01T00:00:00Z"
        accepted = approvals.apply_label(
            self.state, "pmoa:approved", self.actor, "write", "2", self.when, timestamp
        )
        self.assertFalse(accepted)
        self.assertEqual(self.task["status"], "needs_approval")

    @patch.object(orchestrator, "request_json")
    def test_router_persists_authenticated_label_decision(self, request):
        self.audit()
        store = Mock(repo_url="https://api.github.com/repos/owner/repo", headers={})
        store.load.return_value = self.state
        request.return_value = {"permission": "write", "user": {"id": 123}}
        orchestrator.run(self.root, store, "repo#1", self.issue, "a" * 40, "2",
                         decision=("pmoa:approved", self.actor))
        request.assert_called_once_with(
            "https://api.github.com/repos/owner/repo/collaborators/reviewer/permission", {},
        )
        store.save.assert_called_once()
        persisted = json.loads((self.root / "pmoa/state/tasks.json").read_text())
        self.assertEqual(persisted["tasks"][0]["status"], "done")
