"""Integration tests for pmoa.jarvis_mission unified controller and CLI."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from pmoa import jarvis_mission as mission


class JarvisMissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.repo_root = Path(__file__).resolve().parents[2]
        self.opp_file = self.tmp_path / "opportunities.json"
        self.deliv_root = self.tmp_path / "deliverables"
        self.kaizen_file = self.tmp_path / "kaizen_history.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_tick_prioritizes_business_product_before_idle_kaizen(self):
        ctrl = mission.MissionController(
            self.repo_root,
            opportunities_file=self.opp_file,
            deliverables_root=self.deliv_root,
            kaizen_history_file=self.kaizen_file,
        )

        # Cycle 1: top qualified P1 (opp-hec-healtheye-qxflow) has no package yet -> builds product & skips kaizen
        r1 = ctrl.tick(offline=True, available_ram_mb=5000, now_ts=1_800_000_000.0)
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["phase_executed"], "product_factory")
        self.assertEqual(r1["product_build"]["opportunity"]["opportunity_id"], "opp-hec-healtheye-qxflow")
        self.assertFalse(r1["kaizen"]["executed"])
        self.assertEqual(r1["kaizen"]["reasons"], ["preempted_by_business_product_work"])

        # Mark remaining qualified P1 opps as already drafted/archived to verify idle kaizen fires once business backlog is clear
        for opp in ctrl.store.list_opportunities(priority_tier="priority_1", status="qualified"):
            ctrl.store.mark_status(opp["opportunity_id"], "archived")

        r2 = ctrl.tick(offline=True, available_ram_mb=5000, now_ts=1_800_004_000.0)
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["phase_executed"], "kaizen")
        self.assertTrue(r2["kaizen"]["executed"])

        status = ctrl.status(available_ram_mb=5000)
        self.assertEqual(status["identity"], "JARVIS (COIPO)")
        self.assertEqual(status["deliverables"]["verified"], 1)
        self.assertEqual(status["kaizen"]["runs_total"], 1)

    def test_cli_flags_status_scan_build_and_kaizen_dry_run(self):
        base_args = [
            "--repo-root", str(self.repo_root),
            "--opportunities-file", str(self.opp_file),
            "--deliverables-root", str(self.deliv_root),
            "--kaizen-history-file", str(self.kaizen_file),
        ]
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(mission.main(base_args + ["--scan-opportunities", "--offline"]), 0)
            self.assertEqual(mission.main(base_args + ["--build-product", "opp-hec-healtheye-qxflow"]), 0)
            self.assertEqual(mission.main(base_args + ["--kaizen-tick", "--dry-run", "--offline"]), 0)
            self.assertEqual(mission.main(base_args + ["--status"]), 0)
        # Dry run must not write kaizen_history.json
        self.assertFalse(self.kaizen_file.exists())


if __name__ == "__main__":
    unittest.main()
