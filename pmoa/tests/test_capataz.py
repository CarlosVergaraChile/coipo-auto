"""Tests for pmoa.capataz telemetry, DESCONOCIDO expired-heartbeat rule, and two-cycle sync."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pmoa import capataz, continuity


class CapatazTests(unittest.TestCase):
    def test_parse_agy_usage_extracts_gemini_and_claude_pools(self):
        sample = (
            "Gemini Models\tWeekly Limit Remaining\t63%\t2026-12-19T16:47:40Z\n"
            "Gemini Models\tFive Hour Limit Remaining\t26%\t2026-12-13T02:47:40Z\n"
            "Claude and GPT models\tWeekly Limit Remaining\t100%\t\n"
            "Claude and GPT models\tFive Hour Limit Remaining\t100%\t\n"
        )
        pools = capataz.parse_agy_usage(sample, verified_at_utc="2026-12-13T01:13:00Z")
        self.assertEqual(pools["gemini"]["weekly_remaining_pct"], 63)
        self.assertEqual(pools["gemini"]["five_hour_remaining_pct"], 26)
        self.assertEqual(pools["gemini"]["weekly_reset_utc"], "2026-12-19T16:47:40Z")
        self.assertEqual(pools["claude"]["weekly_remaining_pct"], 100)
        self.assertEqual(pools["claude"]["five_hour_remaining_pct"], 100)

    def test_expired_and_missing_heartbeat_report_desconocido_never_zero_pct(self):
        with TemporaryDirectory() as tmp:
            reg = Path(tmp) / "reg.json"
            coord = continuity.ContinuityCoordinator(reg, clock=lambda: 1000.0)
            coord.register_agent(
                {"id": "deepseek", "capacity": 1, "activation_mode": "manual_only", "blocker_reason": "no_cli"},
                heartbeat_state=None,
            )
            coord.register_agent(
                {"id": "stale", "capacity": 1, "activation_mode": "on_demand_verified"},
                heartbeat_state="available",
                ttl_seconds=10,
            )
            gauges = {g["agent_id"]: g for g in capataz.build_agent_gauges(coord.state, now_ts=1020.0)}
            self.assertEqual(gauges["deepseek"]["effective_state"], "DESCONOCIDO")
            self.assertIsNone(gauges["deepseek"]["load_pct"])
            self.assertEqual(gauges["stale"]["effective_state"], "DESCONOCIDO")
            self.assertIsNone(gauges["stale"]["load_pct"])
            self.assertEqual(gauges["stale"]["effective_capacity"], 0)

    def test_two_consecutive_cycles_update_wip_elapsed_and_cockpit_summary(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            reg = root / "continuity_registry.json"
            cockpit = root / "cockpit_summary.json"
            tasks = root / "tasks.json"
            tasks.write_text(json.dumps({"tasks": [], "last_run_id": None}), encoding="utf-8")

            now = [2000.0]
            coord = continuity.ContinuityCoordinator(reg, clock=lambda: now[0])
            coord.register_agent(
                {"id": "claude", "capacity": 1, "activation_mode": "on_demand_verified", "verified_free": True, "max_marginal_cost": 0, "quota_status": "verified_available"},
                heartbeat_state="available",
                ttl_seconds=300,
            )
            lease = coord.assign_task("129-audit", "claude", ttl_seconds=300, request_id="req-129")

            now[0] = 2015.0
            s1 = capataz.sync_telemetry(reg, cockpit, tasks, run_id="cycle-1", now_ts=now[0], cycle_number=1)
            g1 = {g["agent_id"]: g for g in s1["agent_gauges"]}["claude"]
            self.assertEqual(s1["commitment_portfolio"]["count"], 1)
            self.assertEqual(s1["commitment_portfolio"]["open_commitments"][0]["id"], "129-audit")
            self.assertEqual(s1["last_run_id"], "cycle-1")
            self.assertEqual(s1["board_summary"]["total_wip"], 1)
            self.assertEqual(g1["wip_count"], 1)
            self.assertEqual(g1["load_pct"], 100.0)
            self.assertEqual(g1["active_tasks"][0]["elapsed_seconds"], 15)

            coord2 = continuity.ContinuityCoordinator(reg, clock=lambda: now[0])
            coord2.heartbeats.release_lease(lease["lease_id"], lease["fence"])
            coord2.save()
            now[0] = 2030.0
            s2 = capataz.sync_telemetry(reg, cockpit, tasks, run_id="cycle-2", now_ts=now[0], cycle_number=2)
            g2 = {g["agent_id"]: g for g in s2["agent_gauges"]}["claude"]
            self.assertEqual(s2["last_run_id"], "cycle-2")
            self.assertEqual(s2["board_summary"]["total_wip"], 0)
            self.assertEqual(g2["wip_count"], 0)
            self.assertEqual(g2["load_pct"], 0.0)
            self.assertEqual(g2["effective_state"], "available")

    def test_manual_and_frozen_channels_never_marked_autonomous(self):
        channels = capataz.probe_local_channels(run_live_exec=False)
        self.assertEqual(channels["deepseek"]["classification"], "manual_only")
        self.assertEqual(channels["meta_ai"]["classification"], "manual_only")
        self.assertEqual(channels["work"]["classification"], "manual_only")
        self.assertEqual(channels["perplexity"]["classification"], "frozen_by_policy")


if __name__ == "__main__":
    unittest.main()
