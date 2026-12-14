"""Unit tests for pmoa.jarvis_kaizen idle DMAIC self-improvement engine."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from pmoa import jarvis_kaizen as kaizen
from pmoa import jarvis_opportunities as opps
from pmoa import jarvis_product_factory as factory


class JarvisKaizenTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.repo_root = Path(__file__).resolve().parents[2]

    def tearDown(self):
        self.tmp.cleanup()

    def test_idle_eligibility_blocks_priority_work_low_ram_and_low_llm_quota(self):
        # 1. Blocked when business/ops active
        res_biz = kaizen.evaluate_idle_eligibility(
            queue_snapshot={"business_queued": 1, "ops_queued": 0},
            available_ram_mb=4096,
            now_ts=10000.0,
        )
        self.assertFalse(res_biz["eligible"])
        self.assertIn("priority_business_work_active", res_biz["reasons"])

        # 2. Blocked when RAM < 2048 MiB
        res_ram = kaizen.evaluate_idle_eligibility(
            queue_snapshot={},
            available_ram_mb=1536,
            now_ts=10000.0,
        )
        self.assertFalse(res_ram["eligible"])
        self.assertTrue(any(r.startswith("insufficient_free_ram_mb:") for r in res_ram["reasons"]))

        # 3. LLM Kaizen blocked on low quota, while deterministic Kaizen passes with 0 cloud quota
        low_quota = {"gemini": {"five_hour_remaining_pct": 10, "weekly_remaining_pct": 50}}
        res_llm = kaizen.evaluate_idle_eligibility(
            queue_snapshot={},
            available_ram_mb=4096,
            agy_usage=low_quota,
            requires_llm=True,
            now_ts=10000.0,
        )
        self.assertFalse(res_llm["eligible"])
        self.assertIn("insufficient_llm_quota_for_idle_kaizen", res_llm["reasons"])

        res_det = kaizen.evaluate_idle_eligibility(
            queue_snapshot={},
            available_ram_mb=4096,
            agy_usage=low_quota,
            requires_llm=False,
            now_ts=10000.0,
        )
        self.assertTrue(res_det["eligible"])
        self.assertFalse(res_det["metrics"]["cloud_quota_checked"])

    def test_kaizen_cycle_respects_cooldown_daily_cap_and_persists_real_metrics(self):
        hist_file = self.tmp_path / "kaizen_history.json"
        deliv_root = self.tmp_path / "deliverables"
        opp_file = self.tmp_path / "opps.json"
        opps.run_opportunity_scan(self.repo_root, state_file=opp_file, offline=True)
        hec = opps.OpportunityStore(opp_file).get("opp-hec-healtheye-qxflow")
        factory.build_product_package(hec, deliv_root)

        t0 = 1_800_000_000.0
        first = kaizen.run_kaizen_cycle(
            self.repo_root,
            history_file=hist_file,
            deliverables_root=deliv_root,
            queue_snapshot={},
            available_ram_mb=5000,
            flow_metrics={"gcs_writes": 10, "gcs_writes_skipped": 190, "requeued_tasks": 0, "avg_queue_wait_seconds": 3.5},
            now_ts=t0,
        )
        self.assertTrue(first["executed"])
        self.assertEqual(first["run"]["measurement_source"], "observed_real")
        self.assertIsNotNone(first["run"]["metric_before"])
        self.assertIsNotNone(first["run"]["metric_after"])

        # Immediate rerun within cooldown must skip
        second = kaizen.run_kaizen_cycle(
            self.repo_root,
            history_file=hist_file,
            deliverables_root=deliv_root,
            queue_snapshot={},
            available_ram_mb=5000,
            now_ts=t0 + 60.0,
        )
        self.assertFalse(second["executed"])
        self.assertTrue(second["skipped"])
        self.assertTrue(any(r.startswith("cooldown_active:") for r in second["reasons"]))

        # Running 4 times across hours hits daily cap on 5th
        for idx in range(1, 4):
            res_n = kaizen.run_kaizen_cycle(
                self.repo_root,
                history_file=hist_file,
                deliverables_root=deliv_root,
                queue_snapshot={},
                available_ram_mb=5000,
                now_ts=t0 + idx * 3700.0,
            )
            self.assertTrue(res_n["executed"])

        capped = kaizen.run_kaizen_cycle(
            self.repo_root,
            history_file=hist_file,
            deliverables_root=deliv_root,
            queue_snapshot={},
            available_ram_mb=5000,
            now_ts=t0 + 4 * 3700.0,
        )
        self.assertFalse(capped["executed"])
        self.assertTrue(any(r.startswith("daily_run_cap_reached:") for r in capped["reasons"]))

    def test_isolated_kaizen_experiment_rolls_back_failure_and_keeps_verified_branch(self):
        sandbox = self.tmp_path / "git_sandbox"
        sandbox.mkdir()
        subprocess.run(["git", "-C", str(sandbox), "init"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(sandbox), "config", "user.email", "test@coipo.local"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(sandbox), "config", "user.name", "COIPO Test"], check=True, capture_output=True)
        (sandbox / "README.md").write_text("base\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(sandbox), "add", "README.md"], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(sandbox), "commit", "-m", "init"], check=True, capture_output=True)

        wt_root = self.tmp_path / "wt_root"
        fail_res = kaizen.run_isolated_kaizen_experiment(
            sandbox,
            "broken-change",
            lambda wt: (wt / "README.md").write_text("broken\n", encoding="utf-8"),
            lambda _wt: False,
            worktrees_dir=wt_root,
        )
        self.assertFalse(fail_res["ok"])
        self.assertTrue(fail_res["rolled_back"])
        branches = subprocess.run(["git", "-C", str(sandbox), "branch"], capture_output=True, text=True, check=True).stdout
        self.assertNotIn("broken-change", branches)

        ok_res = kaizen.run_isolated_kaizen_experiment(
            sandbox,
            "good-change",
            lambda wt: (wt / "README.md").write_text("improved\n", encoding="utf-8"),
            lambda wt: (wt / "README.md").read_text(encoding="utf-8").strip() == "improved",
            worktrees_dir=wt_root,
        )
        self.assertTrue(ok_res["ok"])
        self.assertTrue(ok_res["verified"])
        self.assertTrue(Path(ok_res["worktree_path"]).is_dir())
        subprocess.run(["git", "-C", str(sandbox), "worktree", "remove", "--force", ok_res["worktree_path"]], capture_output=True)

    def test_kaizen_fair_rotation_prevents_starvation_while_alerts_preempt(self):
        hist_file = self.tmp_path / "fair_kaizen_history.json"
        deliv_root = self.tmp_path / "deliverables"
        seen = []
        t0 = 1_800_000_000.0
        for idx in range(5):
            res = kaizen.run_kaizen_cycle(
                self.repo_root,
                history_file=hist_file,
                deliverables_root=deliv_root,
                queue_snapshot={},
                available_ram_mb=5000,
                flow_metrics={"gcs_writes": 10, "gcs_writes_skipped": 190, "requeued_tasks": 0, "avg_queue_wait_seconds": 3.5},
                now_ts=t0 + idx * 3700.0,
                force=True,
            )
            self.assertTrue(res["executed"])
            seen.append(res["run"]["candidate_id"])
        # All 5 distinct candidates must execute across 5 cycles (zero starvation).
        self.assertEqual(len(set(seen)), 5, f"Expected all 5 candidates, got {seen}")

        # Operational alert (priority 95) still preempts routine LRU rotation.
        preempt = kaizen.run_kaizen_cycle(
            self.repo_root,
            history_file=hist_file,
            deliverables_root=deliv_root,
            queue_snapshot={},
            available_ram_mb=5000,
            flow_metrics={"gcs_writes": 10, "gcs_writes_skipped": 190, "requeued_tasks": 9, "avg_queue_wait_seconds": 3.5},
            now_ts=t0 + 6 * 3700.0,
            force=True,
        )
        self.assertTrue(preempt["executed"])
        self.assertEqual(preempt["run"]["candidate_id"], "kaizen-worker-flow-health")


if __name__ == "__main__":
    unittest.main()
