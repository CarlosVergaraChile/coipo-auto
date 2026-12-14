"""Static checks on production workflows: no automatic publication, SHA-bound gate before deploy."""
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[2]
WF = REPO / ".github" / "workflows"


def _load(name):
    return yaml.safe_load((WF / name).read_text(encoding="utf-8"))


def _triggers(doc):
    # PyYAML (YAML 1.1) parses the bare key `on` as boolean True.
    return doc.get("on", doc.get(True))


def _text(name):
    return (WF / name).read_text(encoding="utf-8")


PRODUCTION = (
    "jarvis-cloudrun-deploy.yml",
    "pmoa-jarvis-deploy.yml",
    "pmoa-hostinger-deploy.yml",
    "pmoa-healtheye-visual-deploy.yml",
)


class ProductionWorkflowTriggerTest(unittest.TestCase):
    def test_production_workflows_have_no_push_trigger(self):
        for name in PRODUCTION:
            with self.subTest(workflow=name):
                self.assertNotIn("push", _triggers(_load(name)))

    def test_production_workflows_require_approved_sha_input(self):
        for name in PRODUCTION:
            with self.subTest(workflow=name):
                triggers = _triggers(_load(name))
                if name == "pmoa-jarvis-deploy.yml":
                    self.assertEqual(triggers["pull_request_target"]["types"], ["labeled"])
                    self.assertNotIn("workflow_dispatch", triggers)
                else:
                    dispatch = triggers["workflow_dispatch"]
                    spec = dispatch["inputs"]["approved_sha"]
                    self.assertTrue(spec["required"])
                    self.assertEqual(spec["type"], "string")

    def test_no_production_workflow_confirms_production_from_push_event(self):
        for name in PRODUCTION:
            with self.subTest(workflow=name):
                self.assertNotIn("github.event_name == 'push'", _text(name))


class ProductionWorkflowGateTest(unittest.TestCase):
    def _deploy_jobs(self, name):
        jobs = _load(name)["jobs"]
        return {k: v for k, v in jobs.items() if k != "gate"}

    def test_each_deploy_job_needs_gate_and_gate_runs_authorize(self):
        for name in PRODUCTION:
            with self.subTest(workflow=name):
                jobs = _load(name)["jobs"]
                self.assertIn("gate", jobs)
                for job_name, job in self._deploy_jobs(name).items():
                    if job_name == "gate":
                        continue
                    needs = job.get("needs")
                    needs = [needs] if isinstance(needs, str) else (needs or [])
                    self.assertIn("gate", needs, f"{name}:{job_name} must need gate")
                run_steps = " ".join(str(s.get("run", "")) for s in jobs["gate"]["steps"])
                self.assertIn("production_gate.py authorize", run_steps)

    def test_deploy_checks_out_approved_sha_not_branch_head(self):
        for name in PRODUCTION:
            with self.subTest(workflow=name):
                for job_name, job in self._deploy_jobs(name).items():
                    for step in job["steps"]:
                        if (step.get("uses") or "").startswith("actions/checkout") and \
                           "repository" not in (step.get("with") or {}):
                            expected_ref = (
                                "${{ needs.gate.outputs.approved_sha }}"
                                if name == "pmoa-jarvis-deploy.yml"
                                else "${{ inputs.approved_sha }}"
                            )
                            self.assertEqual((step.get("with") or {}).get("ref"),
                                             expected_ref,
                                             f"{name}:{job_name} checkout must pin approved_sha")

    def test_gate_job_requires_main_ref_before_authorizing(self):
        for name in PRODUCTION:
            with self.subTest(workflow=name):
                steps = _load(name)["jobs"]["gate"]["steps"]
                self.assertEqual(steps[0].get("run"), 'test "$GITHUB_REF" = refs/heads/main')

    def test_hostinger_manual_gate_binds_cartera_source_sha(self):
        steps = _load("pmoa-hostinger-deploy.yml")["jobs"]["gate"]["steps"]
        authorize = [s for s in steps if "production_gate.py authorize" in str(s.get("run", ""))]
        self.assertEqual(len(authorize), 1)
        self.assertIn("--require-text", authorize[0]["run"])
        self.assertIn('--require-text "HOSTINGER_SOURCE_SHA=$CARTERA_SOURCE_SHA"', authorize[0]["run"])

    def test_hostinger_gate_emits_validated_cartera_sha_and_deploy_consumes_output(self):
        doc = _load("pmoa-hostinger-deploy.yml")
        gate_job = doc["jobs"]["gate"]
        self.assertIn("cartera_source_sha", gate_job.get("outputs") or {})
        authorize = [s for s in gate_job["steps"] if "production_gate.py authorize" in str(s.get("run", ""))][0]
        self.assertIn("^[a-f0-9]{40}$", authorize["run"])
        deploy_job = doc["jobs"]["deploy"]
        self.assertEqual(
            (deploy_job.get("env") or {}).get("HOSTINGER_SOURCE_SHA"),
            "${{ needs.gate.outputs.cartera_source_sha }}",
        )
        cartera_steps = [
            s for s in deploy_job["steps"]
            if (s.get("with") or {}).get("repository") == "CarlosVergaraChile/cartera-staging"
        ]
        self.assertEqual(len(cartera_steps), 1)
        self.assertEqual(cartera_steps[0]["with"]["ref"], "${{ needs.gate.outputs.cartera_source_sha }}")

    def test_cloudrun_deploy_declares_production_environment(self):
        doc = _load("jarvis-cloudrun-deploy.yml")
        self.assertEqual(doc["jobs"]["deploy"].get("environment"), "cloudrun-production")

    def test_credential_preflight_has_no_push_trigger(self):
        triggers = _triggers(_load("coipo-credential-preflight.yml"))
        self.assertNotIn("push", triggers)
        self.assertIn("workflow_dispatch", triggers)

    def test_healtheye_visual_deploy_binds_healtheye_lab_sha_and_environment(self):
        doc = _load("pmoa-healtheye-visual-deploy.yml")
        gate_job = doc["jobs"]["gate"]
        self.assertIn("healtheye_lab_sha", gate_job.get("outputs") or {})
        authorize = [s for s in gate_job["steps"] if "production_gate.py authorize" in str(s.get("run", ""))][0]
        self.assertIn('--require-text "HEALTHEYE_LAB_SHA=$HEALTHEYE_LAB_SHA"', authorize["run"])
        self.assertIn("^[a-f0-9]{40}$", authorize["run"])
        deploy_job = doc["jobs"]["deploy"]
        self.assertEqual(deploy_job.get("environment"), "hostinger-production")
        lab_steps = [
            s for s in deploy_job["steps"]
            if (s.get("with") or {}).get("repository") == "CarlosVergaraChile/healtheye-lab"
        ]
        self.assertEqual(len(lab_steps), 1)
        self.assertEqual(lab_steps[0]["with"]["ref"], "${{ needs.gate.outputs.healtheye_lab_sha }}")


class AutoMergeProductionRefusalTest(unittest.TestCase):
    def test_auto_merge_refuses_production_paths_before_merging(self):
        text = _text("pmoa-auto-merge.yml")
        self.assertIn("production_gate.py paths", text)
        check = text.index("production_gate.py paths")
        merge = text.index('gh api --method PUT "$endpoint/merge"')
        self.assertLess(check, merge, "production path check must run before the merge call")

    def test_auto_merge_has_checkout_for_gate_script(self):
        steps = _load("pmoa-auto-merge.yml")["jobs"]["merge"]["steps"]
        self.assertTrue(any((s.get("uses") or "").startswith("actions/checkout") for s in steps))


class AutomaticJarvisDeployTest(unittest.TestCase):
    def test_jarvis_deploy_runs_on_authorized_production_label(self):
        workflow = _load("pmoa-jarvis-deploy.yml")
        self.assertIn(
            "github.event.pull_request && github.event.label.name == 'pmoa:production-approved'",
            workflow["jobs"]["gate"]["if"],
        )
        gate_run = " ".join(
            str(step.get("run", "")) for step in workflow["jobs"]["gate"]["steps"]
        )
        self.assertIn("--approved-label-trigger", gate_run)
        self.assertNotIn("--dispatch-actor-id", gate_run)

    def test_jarvis_deploy_keeps_production_environment_and_target(self):
        workflow = _load("pmoa-jarvis-deploy.yml")
        self.assertEqual(workflow["jobs"]["deploy"]["environment"], "hostinger-production")
        self.assertEqual(workflow["env"]["TARGET_ROUTE"], "jarvis/")
        self.assertEqual(workflow["env"]["CONFIRM_PRODUCTION"], "true")
        self.assertEqual(workflow["jobs"]["gate"]["env"]["PR_NUMBER"],
                         "${{ github.event.pull_request.number }}")
        self.assertEqual(workflow["jobs"]["deploy"]["timeout-minutes"], 15)


if __name__ == "__main__":
    unittest.main()
