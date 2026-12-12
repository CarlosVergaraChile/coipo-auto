"""Offline end-to-end integration tests for PRs #142, #143, #144, and #145."""

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import threading
import unittest

from pmoa.agent_heartbeat import HeartbeatRegistry
from pmoa.agent_mailbox import parse_issue
from pmoa.coipo_dispatcher import plan_dispatch
from pmoa.ollama_guardrails import (
    classify_and_route,
    deterministic_calc,
    run_local_ollama_bounded,
    validate_mailbox_json,
)


class MemoryStore:
    """Minimal CoordinationStore-compatible atomic mutate contract."""

    def __init__(self):
        self.state = {"heartbeats": {}, "leases": {}, "fences": {}}

    def mutate(self, fn):
        changed = bool(fn(self.state))
        return self.state, changed


class AutonomyIntegrationTests(unittest.TestCase):
    def test_mailbox_accepts_agent_title_suffixes(self):
        for recipient in ("gemini", "codex"):
            issue = {
                "state": "open",
                "title": f"[COIPO mailbox] {recipient} — task detail",
                "user": {"login": "owner"},
                "body": json.dumps(
                    {
                        "protocol": "coipo-mailbox-v1",
                        "recipient": recipient,
                        "sender": "antigravity",
                        "task": "integrate",
                        "request_id": f"req-{recipient}-1",
                    }
                ),
            }
            parsed = parse_issue(issue, recipient, "owner")
            self.assertIsNotNone(parsed)
            self.assertEqual(parsed["task"], "integrate")

    def test_heartbeat_lifecycle_feeds_dispatch_guards(self):
        now = [100.0]
        reg = HeartbeatRegistry(store=MemoryStore(), clock=lambda: now[0])
        reg.register_heartbeat("worker", ttl_seconds=10)
        lease = reg.acquire_lease("worker", "old-task", ttl_seconds=5)
        self.assertIsNotNone(lease)
        expired_lease_hb = dict(reg._state["heartbeats"]["worker"])

        now[0] = 106.0
        self.assertEqual(reg.effective_state("worker"), "unknown")
        self.assertEqual(reg.recover_expired_leases(), 1)
        self.assertIsNone(reg.acquire_lease("worker", "new-task", ttl_seconds=5))

        reg.register_heartbeat("worker", ttl_seconds=10)
        fresh_hb = dict(reg._state["heartbeats"]["worker"])
        agent = {
            "id": "worker",
            "capabilities": ["x"],
            "capacity": 1,
            "verified_free": True,
            "max_marginal_cost": 0,
            "quota_status": "verified_available",
        }
        task = {"id": "t", "capability": "x", "value": 1}

        expired_plan = plan_dispatch(
            [task],
            [agent],
            heartbeats={"worker": expired_lease_hb},
            now_ts=106.0,
            now_iso="2026-12-12T00:00:00Z",
        )
        self.assertEqual(expired_plan["assignments"], [])

        fresh_plan = plan_dispatch(
            [task],
            [agent],
            heartbeats={"worker": fresh_hb},
            now_ts=106.0,
            now_iso="2026-12-12T00:00:00Z",
        )
        self.assertEqual(len(fresh_plan["assignments"]), 1)
        self.assertEqual(fresh_plan["assignments"][0]["task_id"], "t")
        self.assertEqual(fresh_plan["assignments"][0]["agent_id"], "worker")

    def test_dispatch_priorities_exclusions_quotas_and_freeze(self):
        agents = []
        for aid in ("a", "b", "unknown", "quota", "perplexity"):
            agents.append(
                {
                    "id": aid,
                    "capabilities": ["work"],
                    "capacity": 2,
                    "verified_free": True,
                    "max_marginal_cost": 0,
                    "quota_status": "verified_available",
                }
            )
        agents[3]["quota_status"] = "unverified"
        tasks = [
            {"id": "revenue", "capability": "work", "value": 1, "category": "revenue_deliverable"},
            {"id": "p0", "capability": "work", "value": 10, "unblocks_p0": True},
            {"id": "duplicate", "capability": "work", "value": 500, "exclusive_groups": ["same"]},
            {"id": "other", "capability": "work", "value": 2, "exclusive_groups": ["same"]},
        ]
        heartbeats = {a["id"]: {"state": "available", "expires_at_ts": 999} for a in agents}
        heartbeats["unknown"]["state"] = "unknown"

        plan = plan_dispatch(
            tasks,
            agents,
            heartbeats=heartbeats,
            now_ts=100,
            now_iso="2026-12-12T00:00:00Z",
        )
        task_ids = {item["task_id"] for item in plan["assignments"]}
        self.assertTrue({"revenue", "p0", "duplicate"} <= task_ids)
        self.assertNotIn("other", task_ids)
        self.assertNotIn("unknown", plan["eligible_agents"])
        self.assertNotIn("quota", plan["eligible_agents"])
        self.assertNotIn("perplexity", plan["eligible_agents"])

    def test_ollama_guardrails_with_loopback_http_mock(self):
        self.assertEqual(deterministic_calc("(1250 * 0.19) + 45"), 282.5)
        payload = {"protocol": "coipo-mailbox-v1", "recipient": "codex", "sender": "gemini", "task": "review"}
        self.assertTrue(validate_mailbox_json(json.dumps(payload))["valid"])
        self.assertEqual(classify_and_route("inspect", repo="Carlos Solar/project")["decision"], "block")
        self.assertEqual(
            classify_and_route("deploy production", repo="CarlosVergaraChile/coipo-auto")["decision"],
            "escalate",
        )
        self.assertEqual(
            classify_and_route("pr review and merge", repo="CarlosVergaraChile/coipo-auto")["decision"],
            "escalate",
        )

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["Content-Length"])
                request = json.loads(self.rfile.read(length))
                assert request["options"]["num_predict"] == 200
                body = json.dumps(
                    {"response": json.dumps(payload), "eval_count": 4, "eval_duration": 1_000_000_000}
                ).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_args):
                pass

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result = run_local_ollama_bounded(
                "format mailbox",
                base_url=f"http://127.0.0.1:{server.server_port}",
                task="format mailbox",
                repo="CarlosVergaraChile/coipo-auto",
                expect_mailbox_json=True,
                timeout=2,
            )
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["parsed"]["recipient"], "codex")

    def test_live_playbook_catalog_and_three_recipes_exist(self):
        root = Path(__file__).resolve().parents[2]
        readme = root / "playbook" / "README.md"
        self.assertTrue(readme.is_file())
        text = readme.read_text(encoding="utf-8")
        recipes = (
            "coipo-mailbox-dispatch",
            "deterministic-ollama-guardrails",
            "multiagent-parallel-worktrees",
        )
        for name in recipes:
            skill = root / "playbook" / "skills" / name / "SKILL.md"
            self.assertTrue(skill.is_file())
            self.assertIn("name:", skill.read_text(encoding="utf-8"))
            self.assertIn(name, text)


if __name__ == "__main__":
    unittest.main()
