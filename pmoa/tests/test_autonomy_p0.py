"""Tests for COIPO mailbox suffixed-title parsing (#138) and priority/quota dispatcher (#140)."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pmoa import agent_mailbox, coipo_dispatcher


def _issue(title, recipient="gemini", owner="CarlosVergaraChile", state="open", extra=None):
    payload = {
        "protocol": "coipo-mailbox-v1",
        "sender": "chatgpt",
        "recipient": recipient,
        "request_id": "req-test-1",
        "task": "Execute verified task",
    }
    data = {
        "number": 140,
        "state": state,
        "title": title,
        "user": {"login": owner},
        "body": json.dumps(payload),
    }
    if extra:
        data.update(extra)
    return data


class MailboxSuffixedTitleTests(unittest.TestCase):
    def test_accepts_exact_and_delimited_suffixed_titles(self):
        for title in (
            "[COIPO mailbox] gemini",
            "[COIPO mailbox] gemini — P0 Asignación",
            "[COIPO mailbox] gemini: coipo-task",
            "[COIPO mailbox] gemini - follow up",
            "[COIPO mailbox] gemini – en dash",
            "[COIPO mailbox] gemini extra",
        ):
            parsed = agent_mailbox.parse_issue(_issue(title, recipient="gemini"), "gemini", "CarlosVergaraChile")
            self.assertIsNotNone(parsed, title)
            self.assertEqual(parsed["recipient"], "gemini")

    def test_rejects_partial_prefix_and_security_violations(self):
        self.assertIsNone(agent_mailbox.parse_issue(_issue("[COIPO mailbox] gemini2"), "gemini", "CarlosVergaraChile"))
        self.assertIsNone(agent_mailbox.parse_issue(_issue("[COIPO mailbox] gemini", recipient="codex"), "gemini", "CarlosVergaraChile"))
        self.assertIsNone(agent_mailbox.parse_issue(_issue("[COIPO mailbox] gemini", owner="other"), "gemini", "CarlosVergaraChile"))
        self.assertIsNone(agent_mailbox.parse_issue(_issue("[COIPO mailbox] gemini", state="closed"), "gemini", "CarlosVergaraChile"))
        self.assertIsNone(agent_mailbox.parse_issue(_issue("[COIPO mailbox] gemini", extra={"pull_request": {}}), "gemini", "CarlosVergaraChile"))

    def test_sha256_manifest_and_evidence_file_parser(self):
        with TemporaryDirectory() as tmp:
            sample = Path(tmp) / "sample.txt"
            manifest = Path(tmp) / "SHA256SUMS.txt"
            ev_file = Path(tmp) / "ev.json"
            sample.write_text("coipo-ok\n", encoding="utf-8")
            ev_file.write_text('{"request_id":"req-1"}', encoding="utf-8")
            result = agent_mailbox._sha256_manifest([str(sample)], output=str(manifest))
            self.assertEqual(len(result["manifest_sha256"]), 64)
            self.assertTrue(manifest.exists())
            parsed = agent_mailbox._build_parser().parse_args(
                ["report", "--issue", "138", "--agent", "antigravity", "--status", "completed", "--evidence-file", str(ev_file)]
            )
            self.assertEqual(parsed.evidence_file, str(ev_file))


class CoipoDispatcherTests(unittest.TestCase):
    def setUp(self):
        self.now_ts = 1797102600.0
        self.now_iso = "2026-12-12T19:10:00Z"

    def _agent(self, aid, caps=("ops",), **overrides):
        base = {
            "id": aid,
            "capabilities": list(caps),
            "capacity": 1,
            "verified_free": True,
            "max_marginal_cost": 0,
            "quota_status": "verified_available",
        }
        base.update(overrides)
        return base

    def test_unknown_quota_and_nonzero_cost_blocked(self):
        agents = [
            self._agent("a1", quota_status="unknown"),
            self._agent("a2", max_marginal_cost=1),
            self._agent("a3", verified_free=False),
        ]
        tasks = [{"id": "t1", "capability": "ops", "value": 100}]
        plan = coipo_dispatcher.plan_dispatch(tasks, agents, now_iso=self.now_iso, now_ts=self.now_ts)
        self.assertEqual(plan["eligible_agents"], [])
        self.assertEqual(plan["assignments"], [])
        self.assertEqual(len(plan["ineligible_agents"]), 3)

    def test_perplexity_frozen_until_reevaluation_date(self):
        agents = [self._agent("perplexity", caps=("research",))]
        tasks = [{"id": "t1", "capability": "research", "value": 80}]
        before = coipo_dispatcher.plan_dispatch(tasks, agents, now_iso="2026-12-18T23:59:00Z", now_ts=self.now_ts)
        self.assertEqual(before["assignments"], [])
        self.assertIn("perplexity_frozen_until_2026-12-19", before["ineligible_agents"][0]["reasons"])

        on_date = coipo_dispatcher.plan_dispatch(tasks, agents, now_iso="2026-12-19T00:00:00Z", now_ts=self.now_ts)
        self.assertEqual([(a["task_id"], a["agent_id"]) for a in on_date["assignments"]], [("t1", "perplexity")])

    def test_heartbeat_silence_expired_or_busy_never_available(self):
        agents = [
            self._agent("silent"),
            self._agent("expired"),
            self._agent("busy"),
            self._agent("ready"),
        ]
        heartbeats = {
            "expired": {"state": "available", "expires_at_ts": self.now_ts - 1},
            "busy": {"state": "busy", "expires_at_ts": self.now_ts + 300},
            "ready": {"state": "available", "expires_at_ts": self.now_ts + 300},
        }
        tasks = [{"id": "t1", "capability": "ops", "value": 50}]
        plan = coipo_dispatcher.plan_dispatch(tasks, agents, heartbeats=heartbeats, now_iso=self.now_iso, now_ts=self.now_ts)
        self.assertEqual(plan["eligible_agents"], ["ready"])
        self.assertEqual([(a["task_id"], a["agent_id"]) for a in plan["assignments"]], [("t1", "ready")])

    def test_mutual_exclusion_and_revenue_priority_and_dependencies(self):
        agents = [self._agent("g1", caps=("ops",), capacity=2)]
        tasks = [
            {"id": "t_low", "capability": "ops", "value": 500, "exclusive_groups": ["shared_file"]},
            {"id": "t_rev", "capability": "ops", "value": 100, "category": "revenue_deliverable", "exclusive_groups": ["shared_file"]},
            {"id": "t_dep", "capability": "ops", "value": 200, "depends": ["t_rev"]},
        ]
        plan = coipo_dispatcher.plan_dispatch(tasks, agents, now_iso=self.now_iso, now_ts=self.now_ts)
        self.assertEqual([(a["task_id"], a["agent_id"]) for a in plan["assignments"]], [("t_rev", "g1")])
        skipped = {item["id"]: item["reason"] for item in plan["skipped_tasks"]}
        self.assertEqual(skipped["t_dep"], "dependencies_unmet")
        self.assertEqual(skipped["t_low"], "no_eligible_agent_or_capacity_or_exclusion")

    def test_live_demo_dispatches_two_independent_tasks(self):
        demo = coipo_dispatcher.build_live_demo()
        pairs = {(a["task_id"], a["agent_id"]) for a in demo["assignments"]}
        self.assertEqual(pairs, {("issue-138", "antigravity"), ("issue-140", "gemini")})
        self.assertIn("issue-138", demo["accepted_receipts"])
        self.assertIn("issue-140", demo["accepted_receipts"])


if __name__ == "__main__":
    unittest.main()
