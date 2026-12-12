import json
from pathlib import Path
import tempfile
import unittest

from pmoa.continuity import (
    ContinuityCoordinator,
    OwnershipConflictError,
    ScopeIsolationError,
    SensitiveDataError,
    main as continuity_main,
    verify_backup_restoration,
)


class FakeClock:
    def __init__(self, initial=1797102600.0):
        self.now = float(initial)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += float(seconds)


class ContinuityTests(unittest.TestCase):
    def _sample_roster(self):
        return [
            {
                "id": "antigravity",
                "capabilities": ["coordination", "pr_review", "json_qa"],
                "capacity": 2,
                "verified_free": True,
                "max_marginal_cost": 0,
                "quota_status": "verified_available",
            },
            {
                "id": "codex",
                "capabilities": ["code_exec", "pr_review"],
                "capacity": 1,
                "verified_free": True,
                "max_marginal_cost": 0,
                "quota_status": "verified_available",
                "activation_mode": "on_demand",
            },
            {
                "id": "ollama_local",
                "capabilities": ["json_qa", "classification"],
                "capacity": 2,
                "verified_free": True,
                "max_marginal_cost": 0,
                "quota_status": "verified_available",
                "endpoint": "http://127.0.0.1:11434",
            },
            {
                "id": "claude",
                "capabilities": ["scientific_standard"],
                "capacity": 1,
                "verified_free": False,
                "max_marginal_cost": None,
                "quota_status": "unknown",
                "channel_status": "blocked",
                "blocker_reason": "GH_TOKEN_invalido",
            },
            {
                "id": "perplexity",
                "capabilities": ["web_research"],
                "capacity": 1,
                "verified_free": True,
                "max_marginal_cost": 0,
                "quota_status": "verified_available",
            },
        ]

    def test_persistent_registry_and_result_logging(self):
        with tempfile.TemporaryDirectory() as tmp:
            reg_path = Path(tmp) / "continuity_registry.json"
            clock = FakeClock()
            c1 = ContinuityCoordinator(reg_path, clock=clock)
            c1.upsert_task({"id": "141", "title": "Paquete comercial", "capability": "coordination"})
            c1.record_result(
                "141",
                product="PostalEye",
                owner="antigravity",
                commit_sha="abc1234",
                command="node --test tests/postal_demo_node.mjs",
                result="SLA y CSV verificados",
                limitations="Datos simulados",
                next_decision="Aprobacion humana",
                test_summary="4/4 PASS",
            )
            c2 = ContinuityCoordinator(reg_path, clock=clock)
            self.assertEqual(c2.state["tasks"]["141"]["status"], "completed")
            self.assertEqual(c2.state["results_log"][0]["product"], "PostalEye")
            self.assertEqual(c2.state["results_log"][0]["test_summary"], "4/4 PASS")

    def test_exclusive_ownership_and_strict_scope_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            clock = FakeClock()
            coord = ContinuityCoordinator(Path(tmp) / "reg.json", clock=clock)
            coord.register_agent({"id": "antigravity", "verified_free": True, "max_marginal_cost": 0, "quota_status": "verified_available"}, heartbeat_state="available")
            coord.register_agent({"id": "codex", "verified_free": True, "max_marginal_cost": 0, "quota_status": "verified_available"}, heartbeat_state="available")
            coord.upsert_task({"id": "134-postal", "capability": "code_exec"})
            coord.upsert_task({"id": "129", "capability": "scientific_standard", "scope_lock": "claude"})

            lease = coord.assign_task("134-postal", "antigravity", ttl_seconds=60)
            self.assertEqual(lease["agent_id"], "antigravity")
            with self.assertRaises(OwnershipConflictError):
                coord.assign_task("134-postal", "codex", ttl_seconds=60)
            with self.assertRaises(ScopeIsolationError):
                coord.assign_task("129", "codex", ttl_seconds=60)

    def test_disconnected_detection_recovery_and_reassignment(self):
        with tempfile.TemporaryDirectory() as tmp:
            clock = FakeClock()
            coord = ContinuityCoordinator(Path(tmp) / "reg.json", clock=clock)
            roster = self._sample_roster()
            for ag in roster:
                hb = "blocked" if ag["id"] == "claude" else "available"
                coord.register_agent(ag, heartbeat_state=hb, ttl_seconds=60)

            coord.upsert_task({"id": "t-review", "capability": "pr_review", "value": 100})
            coord.upsert_task({"id": "129", "capability": "scientific_standard", "scope_lock": "claude", "owner": "claude", "status": "blocked"})
            coord.assign_task("t-review", "codex", ttl_seconds=30)

            # Advance past codex lease TTL -> codex expires / becomes recoverable
            clock.advance(45)
            coord.register_agent(roster[0], heartbeat_state="available", ttl_seconds=120)
            agents_status = {a["id"]: a["status"] for a in coord.detect_disconnected_agents(now_ts=clock(), now_iso="2026-12-12T20:00:00Z")}
            self.assertEqual(agents_status["antigravity"], "active")
            self.assertEqual(agents_status["claude"], "blocked")
            self.assertEqual(agents_status["perplexity"], "frozen_policy")
            self.assertEqual(agents_status["codex"], "on_demand")

            rec = coord.recover_interrupted_tasks()
            self.assertEqual(rec["recovered_task_ids"], ["t-review"])
            self.assertEqual(coord.state["tasks"]["t-review"]["status"], "interrupted_recoverable")

            reassigned = coord.reassign_blocked_tasks(now_iso="2026-12-12T20:00:00Z", now_ts=clock())
            self.assertEqual(reassigned["reassigned"], [{"task_id": "t-review", "from": None, "to": "antigravity"}])
            self.assertEqual(reassigned["skipped_locked"][0]["task_id"], "129")

    def test_blocker_and_exhausted_quota_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            clock = FakeClock()
            coord = ContinuityCoordinator(Path(tmp) / "reg.json", clock=clock)
            coord.register_agent(
                {"id": "gemini", "capabilities": ["pr_review"], "capacity": 1, "verified_free": True, "max_marginal_cost": 0, "quota_status": "exhausted"},
                heartbeat_state="quota",
            )
            blockers = coord.detect_blockers_and_quotas(now_iso="2026-12-12T20:00:00Z", now_ts=clock())
            self.assertEqual(len(blockers), 1)
            self.assertEqual(blockers[0]["agent_id"], "gemini")

    def test_priority_local_ollama_routing_vs_escalation(self):
        with tempfile.TemporaryDirectory() as tmp:
            clock = FakeClock()
            coord = ContinuityCoordinator(Path(tmp) / "reg.json", clock=clock)
            for ag in self._sample_roster():
                coord.register_agent(ag, heartbeat_state="available", ttl_seconds=300)

            local_pick = coord.select_provider(
                {
                    "id": "qa-tablero",
                    "capability": "json_qa",
                    "description": "Validar json del catalogo publico",
                    "repo": "CarlosVergaraChile/coipo-auto",
                },
                now_iso="2026-12-12T20:00:00Z",
                now_ts=clock(),
            )
            self.assertEqual(local_pick["selected_agent"], "ollama_local")
            self.assertEqual(local_pick["mode"], "ollama_priority")

            escalated_pick = coord.select_provider(
                {
                    "id": "sec-review",
                    "capability": "pr_review",
                    "description": "Revisar seguridad y arquitectura de PR antes de merge",
                    "repo": "CarlosVergaraChile/coipo-auto",
                },
                now_iso="2026-12-12T20:00:00Z",
                now_ts=clock(),
            )
            self.assertEqual(escalated_pick["route"]["decision"], "escalate")
            self.assertNotEqual(escalated_pick["selected_agent"], "ollama_local")

    def test_incremental_backup_secret_guard_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            backups = root / "backups"
            src.mkdir()
            (src / "board.md").write_text("# Board v1\n", encoding="utf-8")
            (src / "state.json").write_text('{"version": 1}\n', encoding="utf-8")

            coord = ContinuityCoordinator(root / "reg.json")
            b1 = coord.create_backup(src, ["board.md", "state.json"], backups, "cut-001")
            self.assertEqual(b1["manifest"]["added"], ["board.md", "state.json"])
            r1 = coord.verify_restore(b1["backup_dir"])
            self.assertTrue(r1["ok"])
            self.assertEqual(r1["verified_files"], 2)

            # Modify one file, keep one unchanged -> incremental delta must record both accurately
            (src / "state.json").write_text('{"version": 2}\n', encoding="utf-8")
            b2 = coord.create_backup(src, ["board.md", "state.json"], backups, "cut-002")
            self.assertEqual(b2["manifest"]["modified"], ["state.json"])
            self.assertEqual(b2["manifest"]["unchanged"], ["board.md"])
            self.assertTrue(coord.verify_restore(b2["backup_dir"])["ok"])

            # Tamper 1 byte -> restoration check MUST fail
            target_copy = Path(b2["backup_dir"]) / "files" / "state.json"
            target_copy.write_text('{"version": 9}\n', encoding="utf-8")
            tampered = verify_backup_restoration(b2["backup_dir"])
            self.assertFalse(tampered["ok"])
            self.assertTrue(tampered["mismatches"])

            # Secret path & token content must be blocked
            (src / "github_token.txt").write_text("harmless\n", encoding="utf-8")
            with self.assertRaises(SensitiveDataError):
                coord.create_backup(src, ["github_token.txt"], backups, "cut-bad-path")

            (src / "notes.md").write_text("token=ghp_1234567890abcdefghijklmnopqrstuvwx\n", encoding="utf-8")
            with self.assertRaises(SensitiveDataError):
                coord.create_backup(src, ["notes.md"], backups, "cut-bad-content")

    def test_cli_self_test(self):
        self.assertEqual(continuity_main(["--self-test"]), 0)


if __name__ == "__main__":
    unittest.main()
