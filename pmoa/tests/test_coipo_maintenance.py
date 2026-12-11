import json
import unittest

from pmoa import jarvis_agent_routes as agents
from pmoa import jarvis_github
from pmoa.scripts import coipo_maintenance as maintenance


class MaintenanceTest(unittest.TestCase):
    def test_report_ignores_activity_noise_and_classifies_review(self):
        def request(method, path, token, **kwargs):
            if path.endswith("Coipo-Cloud-Lab"):
                raise jarvis_github.GitHubRequestError(404, "")
            return 200, {"license": {"spdx_id": "MIT"}, "archived": False, "description": "untrusted"}

        report = maintenance.collect("test", request)
        self.assertEqual(report["projects"]["CarlosVergaraChile/Coipo-Cloud-Lab"], "access_unverified")
        self.assertEqual(report["catalog"]["microsoft/playwright"]["priority"], "eligible_for_evaluation")
        serialized = maintenance.render(report)
        self.assertNotIn("untrusted", serialized)
        self.assertEqual(json.loads(serialized), report)


class RoutesTest(unittest.TestCase):
    def test_selection_respects_mode_cost_capacity_and_load(self):
        routes = [
            agents.Route("off", "review", None, True, 0, 0),
            agents.Route("paid", "review", None, True, 1, 0),
            agents.Route("unavailable", "review", None, False, 0, 0),
            agents.Route("idle", "review", None, True, 0, 0),
            agents.Route("priority", "review", None, True, 0, 1),
        ]
        self.assertEqual(agents.select_route(routes, "review", {"off": "OFF", "priority": "ON"}).agent,
                         "priority")
        self.assertEqual(agents.select_route(routes, "review", {"off": "OFF"}).agent, "idle")

    def test_gemini_requires_free_tier_and_validates_the_return(self):
        def request(url, *, headers, body):
            self.assertEqual(headers["x-goog-api-key"], "fixture")
            return {"candidates": [{"finishReason": "STOP", "content": {
                "parts": [{"text": '{"choice":"microsoft/playwright"}'}],
            }}]}

        with self.assertRaisesRegex(ValueError, "free_tier"):
            agents.gemini_review({}, lambda *args, **kwargs: self.fail("unexpected request"))
        result = agents.gemini_review({
            "PMOA_GEMINI_FREE_TIER_KEY": "fixture", "PMOA_GEMINI_BILLING_DISABLED": "true",
        }, request)
        self.assertEqual(result["executed_by"], "gemini")
