"""Ensure JARVIS publication runs the approved source through existing checks."""
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
WORKFLOW = REPO / ".github" / "workflows" / "pmoa-jarvis-deploy.yml"


class JarvisDeployWorkflowTest(unittest.TestCase):
    def test_authorized_label_event_triggers_bounded_deployment_for_merged_pull_request(self):
        workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        triggers = workflow.get("on", workflow.get(True))
        self.assertEqual(triggers["pull_request_target"]["types"], ["labeled"])
        self.assertIn("pull_request && github.event.label.name == 'pmoa:production-approved'",
                      workflow["jobs"]["gate"]["if"])
        gate_run = "\n".join(step.get("run", "") for step in workflow["jobs"]["gate"]["steps"])
        self.assertIn(".merged_at // empty", gate_run)
        self.assertIn(".merge_commit_sha // empty", gate_run)
        self.assertEqual(workflow["jobs"]["gate"]["timeout-minutes"], 5)
        self.assertEqual(workflow["jobs"]["validate"]["timeout-minutes"], 5)
        self.assertEqual(workflow["jobs"]["deploy"]["timeout-minutes"], 15)

    def test_deploy_waits_for_gate_and_regression_validation(self):
        workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        jobs = workflow["jobs"]
        self.assertEqual(jobs["validate"]["needs"], "gate")
        needs = jobs["deploy"]["needs"]
        self.assertIn("gate", needs)
        self.assertIn("validate", needs)

    def test_validation_checks_the_approved_sha_with_existing_commands(self):
        workflow = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
        steps = workflow["jobs"]["validate"]["steps"]
        checkout = next(step for step in steps if (step.get("uses") or "").startswith("actions/checkout"))
        self.assertEqual(checkout["with"]["ref"], "${{ needs.gate.outputs.approved_sha }}")
        commands = {step.get("run") for step in steps}
        self.assertIn("python3 -m unittest discover -s pmoa/tests -v", commands)
        self.assertIn("node --check jarvis/app.js", commands)
        self.assertIn("node --test pmoa/tests/test_jarvis_result_rendering.js", commands)
        self.assertIn("bash -n pmoa/scripts/hostinger_transaction.sh", commands)


if __name__ == "__main__":
    unittest.main()
