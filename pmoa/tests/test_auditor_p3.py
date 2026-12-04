from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import URLError

from pmoa.scripts import auditor, orchestrator


class AuditorP3Test(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.criteria = [{"path": "smoke.txt", "contains": "QA PASS"}]
        self.commit = "a" * 40
        self.file = self.root / "smoke.txt"

    def test_independent_audit_accepts_valid_evidence_and_records_digest(self):
        content = b"QA PASS\n"
        self.file.write_bytes(content)
        evidence, receipt = auditor.audit_task(self.root, self.criteria, self.commit, "1")
        self.assertEqual(evidence, [{
            "criterion": 0, "path": "smoke.txt", "commit": self.commit,
            "sha256": hashlib.sha256(content).hexdigest(),
        }])
        self.assertEqual(receipt, {
            "run_id": "1", "verdict": "passed", "reason": "criteria_met", "cross_check": "not_requested",
        })

    @patch.object(auditor, "cross_check")
    def test_independent_audit_rejects_unmet_criterion_without_spend(self, cross_check):
        self.file.write_text("QA FAIL")
        reserve = Mock()
        evidence, receipt = auditor.audit_task(
            self.root, self.criteria, self.commit, "1", requested=True,
            enabled=True, key="local-key", reserve=reserve,
        )
        self.assertEqual(evidence, [])
        self.assertEqual(receipt["verdict"], "rejected")
        self.assertEqual(receipt["reason"], "criterion_unmet")
        self.assertEqual(receipt["cross_check"], "deterministic_rejection")
        reserve.assert_not_called()
        cross_check.assert_not_called()

    @patch.object(auditor, "cross_check")
    def test_no_spend_without_label_enablement_key_budget_or_with_large_input(self, cross_check):
        self.file.write_text("QA PASS")
        for requested, enabled, key, expected in [
            (False, True, "local-key", "not_requested"),
            (True, False, "local-key", "disabled_or_missing_key"),
            (True, True, None, "disabled_or_missing_key"),
            (True, True, "local-key", "budget_exhausted"),
        ]:
            with self.subTest(expected=expected):
                reserve = Mock(return_value=False)
                evidence, receipt = auditor.audit_task(
                    self.root, self.criteria, self.commit, "1", requested=requested,
                    enabled=enabled, key=key, reserve=reserve,
                )
                self.assertTrue(evidence)
                self.assertEqual(receipt["verdict"], "passed")
                self.assertEqual(receipt["cross_check"], expected)
                self.assertEqual(reserve.call_count, int(expected == "budget_exhausted"))
        self.file.write_text("QA PASS" + "a" * auditor.MAX_LLM_INPUT)
        reserve = Mock()
        _, receipt = auditor.audit_task(
            self.root, self.criteria, self.commit, "1", requested=True,
            enabled=True, key="local-key", reserve=reserve,
        )
        self.assertEqual(receipt["cross_check"], "input_limit")
        reserve.assert_not_called()
        cross_check.assert_not_called()

    @patch.object(auditor, "cross_check", side_effect=URLError("offline fixture"))
    def test_router_persists_one_call_budget_and_falls_back_after_provider_error(self, cross_check):
        tasks = orchestrator.plan_tasks({"title": "QA", "body": "- First\n- Second"}, "repo#1")
        state = {"tasks": tasks, "last_run_id": None}
        (self.root / "task-1.txt").write_text("first")
        saved = []

        def save(current):
            saved.append(deepcopy(current))

        def fail_after_reservation(*args):
            self.assertEqual(state["audit_llm_run_id"], "1")
            self.assertEqual(saved[-1]["audit_llm_run_id"], "1")
            raise URLError("offline fixture")

        cross_check.side_effect = fail_after_reservation
        options = {"audit_requested": True, "audit_enabled": True, "audit_key": "local-key"}
        orchestrator.process_tasks(state, save, self.root, self.commit, "1", **options)
        self.assertEqual(tasks[0]["status"], "done")
        self.assertEqual(tasks[0]["audit"]["cross_check"], "unavailable")
        self.assertEqual(tasks[1]["status"], "pending")

        (self.root / "task-2.txt").write_text("second")
        orchestrator.process_tasks(state, save, self.root, self.commit, "2", **options)
        self.assertEqual(tasks[1]["status"], "done")
        self.assertEqual(tasks[1]["audit"]["cross_check"], "budget_exhausted")
        cross_check.assert_called_once()

    @patch.object(auditor, "cross_check", return_value="disagrees")
    def test_cross_check_disagreement_is_recorded_without_overriding_criteria(self, cross_check):
        self.file.write_text("QA PASS")
        evidence, receipt = auditor.audit_task(
            self.root, self.criteria, self.commit, "1", requested=True,
            enabled=True, key="local-key", reserve=lambda: True,
        )
        self.assertTrue(evidence)
        self.assertEqual(receipt["verdict"], "passed")
        self.assertEqual(receipt["cross_check"], "disagrees")
        self.assertLessEqual(len(cross_check.call_args.args[1].encode()), auditor.MAX_LLM_INPUT)

    def test_workflow_step_rechecks_receipts_and_rejects_changed_evidence(self):
        root = self.root / "pmoa/evidence/issue-1"
        root.mkdir(parents=True)
        proof = root / "smoke.txt"
        proof.write_text("QA PASS original")
        evidence, receipt = auditor.audit_task(root, self.criteria, self.commit, "1")
        state = self.root / "pmoa/state/tasks.json"
        state.parent.mkdir()
        state.write_text(json.dumps({"tasks": [{
            "id": "smoke", "acceptance_criteria": self.criteria, "evidence": evidence, "audit": receipt,
        }]}))
        event = self.root / "event.json"
        event.write_text('{"inputs":{"issue_number":"1"}}')
        env = {**os.environ, "GITHUB_RUN_ID": "1", "GITHUB_SHA": self.commit, "GITHUB_EVENT_PATH": str(event)}
        cmd = [sys.executable, str(Path(auditor.__file__).resolve())]
        result = subprocess.run(cmd, cwd=self.root, env=env, text=True, capture_output=True, check=True)
        self.assertIn("P3 verified 1 audit receipt(s)", result.stdout)
        proof.write_text("QA PASS changed")
        result = subprocess.run(cmd, cwd=self.root, env=env, text=True, capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("receipt or evidence mismatch", result.stderr)
