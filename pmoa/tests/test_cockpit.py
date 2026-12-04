import unittest

from pmoa.scripts.cockpit import summarize
from pmoa.scripts.orchestrator import plan_tasks


class CockpitTest(unittest.TestCase):
    def test_empty_state_contains_no_simulated_records(self):
        self.assertEqual(summarize({"tasks": [], "last_run_id": None}), {
            "last_run_id": None, "active_tasks": [], "pending_approvals": [], "evidence": [],
        })

    def test_reports_real_blockers_time_attempts_and_evidence(self):
        tasks = plan_tasks({"title": "Example", "body": "- Deliver\n- Review\n- Publish"}, "repo#1")
        deliver, review, publish = tasks
        deliver.update(status="done", attempt_count=1, evidence=[{"path": "delivery.txt"}])
        review.update(status="needs_approval", attempt_count=2, evidence=[{"path": "review.txt"}])
        snapshot = summarize({"tasks": tasks, "last_run_id": "15"})

        self.assertEqual(snapshot["last_run_id"], "15")
        self.assertEqual([item["id"] for item in snapshot["active_tasks"]], [review["id"], publish["id"]])
        self.assertEqual(snapshot["active_tasks"][0]["blocked_by"], [])
        self.assertEqual(snapshot["active_tasks"][1]["blocked_by"], [
            {"id": review["id"], "status": "needs_approval"},
        ])
        self.assertEqual(snapshot["active_tasks"][0]["correction_cycles"], 1)
        self.assertEqual(snapshot["active_tasks"][0]["max_attempts"], 3)
        self.assertEqual(snapshot["active_tasks"][0]["timestamps"], review["timestamps"])
        self.assertEqual(snapshot["pending_approvals"], [{
            "id": review["id"], "project": "repo#1",
            "requested_at": review["timestamps"]["updated_at"], "evidence": review["evidence"],
        }])
        self.assertEqual([item["items"] for item in snapshot["evidence"]], [
            deliver["evidence"], review["evidence"],
        ])
