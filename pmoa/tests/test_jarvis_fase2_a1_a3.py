"""Fase 2, etapas A1-A3: integridad de métricas, contador durable de reencolamientos
y trazabilidad del worker. Pruebas sin red, con relay local y runner falso."""
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from pathlib import Path
from unittest import mock

from pmoa import jarvis_kaizen as kaizen
from pmoa import jarvis_local_worker as worker
from pmoa import jarvis_mcp
from pmoa import jarvis_server


ENV = {
    "JARVIS_ACCESS_TOKEN": "master-passcode-test",
    "JARVIS_MCP_TOKEN": "dedicated-mcp-token-test",
    "JARVIS_WORKER_TOKEN": "dedicated-worker-token-test",
    "JARVIS_SIGNING_SECRET": "signing-secret-test-1234567890",
    "JARVIS_PUBLIC_URL": "https://jarvis.example.test",
}


class A1MissingMetricsTest(unittest.TestCase):
    def test_absent_flow_metrics_are_none_not_zero_and_raise_metric_missing(self):
        out = kaizen._audit_worker_flow_health(None)
        self.assertIn("metric_missing", out["alerts"])
        self.assertIsNone(out["gcs_writes"])
        self.assertIsNone(out["gcs_writes_skipped"])
        self.assertIsNone(out["requeued_tasks"])
        self.assertIsNone(out["avg_queue_wait_seconds"])
        self.assertEqual(
            sorted(out["missing_metrics"]),
            sorted(["gcs_writes", "gcs_writes_skipped", "requeued_tasks", "avg_queue_wait_seconds"]),
        )

    def test_missing_wait_does_not_silence_present_requeue_alert(self):
        out = kaizen._audit_worker_flow_health({
            "gcs_writes": 1, "gcs_writes_skipped": 1, "requeued_tasks": 9,
        })
        self.assertIn("metric_missing", out["alerts"])
        self.assertIn("elevated_requeued_tasks", out["alerts"])
        self.assertIn("avg_queue_wait_seconds", out["missing_metrics"])

    def test_missing_requeue_does_not_silence_present_wait_alert(self):
        out = kaizen._audit_worker_flow_health({
            "gcs_writes": 1, "gcs_writes_skipped": 1, "avg_queue_wait_seconds": 40.0,
        })
        self.assertIn("metric_missing", out["alerts"])
        self.assertIn("high_queue_wait_seconds", out["alerts"])

    def test_null_metric_is_missing_not_zero(self):
        out = kaizen._audit_worker_flow_health({
            "gcs_writes": 0, "gcs_writes_skipped": 0, "requeued_tasks": None, "avg_queue_wait_seconds": None,
        })
        self.assertIsNone(out["requeued_tasks"])
        self.assertIsNone(out["avg_queue_wait_seconds"])
        self.assertIn("metric_missing", out["alerts"])
        self.assertIsNone(out["gcs_skip_ratio"])

    def test_complete_healthy_metrics_produce_no_alert(self):
        out = kaizen._audit_worker_flow_health({
            "gcs_writes": 10, "gcs_writes_skipped": 190, "requeued_tasks": 0, "avg_queue_wait_seconds": 3.5,
        })
        self.assertEqual(out["alerts"], [])
        self.assertEqual(out["missing_metrics"], [])

    def test_durable_requeue_total_is_preferred_over_live_count(self):
        out = kaizen._audit_worker_flow_health({
            "gcs_writes": 1, "gcs_writes_skipped": 1, "requeued_tasks": 0, "requeued_total": 7,
            "avg_queue_wait_seconds": 1.0,
        })
        self.assertEqual(out["requeued_tasks"], 7)
        self.assertIn("elevated_requeued_tasks", out["alerts"])

    def test_status_reports_none_for_wait_without_observations(self):
        with TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            app = jarvis_server.JarvisApp(
                env=ENV,
                state_file=tmp_path / "s.json",
                memory_file=tmp_path / "m.json",
                relay_file=tmp_path / "r.json",
                mcp_clock=lambda: 3000.0,
            )
            status = app.mcp_gateway._call_tool("jarvis_status", {})["structuredContent"]
            self.assertIsNone(status["flow_metrics"]["avg_queue_wait_seconds"])
            self.assertEqual(status["flow_metrics"]["requeued_total"], 0)


class A2DurableRequeueCounterTest(unittest.TestCase):
    def _app(self, tmp_path, clock):
        return jarvis_server.JarvisApp(
            env=ENV,
            state_file=tmp_path / "s.json",
            memory_file=tmp_path / "m.json",
            relay_file=tmp_path / "r.json",
            mcp_clock=lambda: clock[0],
        )

    def test_requeue_increments_root_counter_and_poll_reports_requeued_ids(self):
        with TemporaryDirectory() as tmp:
            clock = [2000.0]
            app = self._app(Path(tmp), clock)
            gw = app.mcp_gateway
            tid = gw._call_tool("jarvis_dispatch_task", {
                "agent": "system_info", "prompt": "flaky", "timeout_seconds": 10,
                "max_attempts": 2, "wait_seconds": 0,
            })["structuredContent"]["task"]["task_id"]

            _, p1 = gw.handle_worker_poll({"worker_id": "w-1", "host": "H", "executors": ["system_info"], "capabilities": {}})
            self.assertEqual(p1["task"]["task_id"], tid)
            self.assertNotIn("requeued", p1)

            clock[0] = 2125.0  # lease TTL = 120 s expired
            _, p2 = gw.handle_worker_poll({"worker_id": "w-2", "host": "H", "executors": ["system_info"], "capabilities": {}})
            # Claim semantics unchanged: the expired task is re-claimed by the polling worker.
            self.assertEqual(p2["task"]["task_id"], tid)
            self.assertEqual(p2["task"]["attempt"], 2)
            self.assertEqual([r["task_id"] for r in p2["requeued"]], [tid])
            self.assertEqual(p2["requeued"][0]["previous_worker_id"], "w-1")
            self.assertTrue(p2["requeued"][0]["previous_lease_id"])
            rec = gw._call_tool("jarvis_get_task", {"task_id": tid})["structuredContent"]["task"]
            self.assertEqual(rec["last_expired_worker_id"], "w-1")
            self.assertEqual(rec["requeue_count"], 1)
            status = gw._call_tool("jarvis_status", {})["structuredContent"]
            self.assertEqual(status["flow_metrics"]["requeued_total"], 1)

    def test_counter_survives_pruning_of_the_requeued_task(self):
        with TemporaryDirectory() as tmp:
            clock = [2000.0]
            tmp_path = Path(tmp)
            app = self._app(tmp_path, clock)
            gw = app.mcp_gateway
            tid = gw._call_tool("jarvis_dispatch_task", {
                "agent": "system_info", "prompt": "flaky", "timeout_seconds": 10,
                "max_attempts": 2, "wait_seconds": 0,
            })["structuredContent"]["task"]["task_id"]
            gw.handle_worker_poll({"worker_id": "w-1", "host": "H", "executors": ["system_info"], "capabilities": {}})
            clock[0] = 2125.0
            _, p2 = gw.handle_worker_poll({"worker_id": "w-2", "host": "H", "executors": ["system_info"], "capabilities": {}})
            lease = p2["task"]["lease_id"]
            code, _ = gw.handle_worker_result({
                "worker_id": "w-2", "task_id": tid, "lease_id": lease,
                "status": "completed", "output": "ok", "executor_used": "system_info", "exit_code": 0,
            })
            self.assertEqual(code, 200)

            before = gw._call_tool("jarvis_status", {})["structuredContent"]["flow_metrics"]["requeued_total"]
            self.assertEqual(before, 1)

            # Force pruning: keep the cap tiny and add active tasks so the finished one is dropped.
            with mock.patch.object(jarvis_mcp, "MAX_STORED_TASKS", 2):
                for i in range(3):
                    gw._call_tool("jarvis_dispatch_task", {
                        "agent": "system_info", "prompt": f"queued-{i}", "timeout_seconds": 10, "wait_seconds": 0,
                    })
                state = gw.relay.read(max_age=0.0)
                self.assertNotIn(tid, state["tasks"], "finished requeued task should have been pruned")

            status = gw._call_tool("jarvis_status", {})["structuredContent"]
            # Live count derived from records undercounts after pruning; the durable total does not.
            self.assertEqual(status["flow_metrics"]["requeued_tasks"], 0)
            self.assertEqual(status["flow_metrics"]["requeued_total"], 1)

            # Persistence across a restart (relay file reloaded from disk).
            reloaded = self._app(tmp_path, [2300.0]).mcp_gateway
            status2 = reloaded._call_tool("jarvis_status", {})["structuredContent"]
            self.assertEqual(status2["flow_metrics"]["requeued_total"], 1)

    def test_counter_is_monotonic_across_multiple_requeues(self):
        with TemporaryDirectory() as tmp:
            clock = [2000.0]
            gw = self._app(Path(tmp), clock).mcp_gateway
            gw._call_tool("jarvis_dispatch_task", {
                "agent": "system_info", "prompt": "flaky", "timeout_seconds": 10,
                "max_attempts": 3, "wait_seconds": 0,
            })
            seen = []
            for step, worker_id in enumerate(["w-1", "w-2"], start=1):
                clock[0] = 2000.0 + step * 200.0
                gw.handle_worker_poll({"worker_id": worker_id, "host": "H", "executors": ["system_info"], "capabilities": {}})
                seen.append(gw._call_tool("jarvis_status", {})["structuredContent"]["flow_metrics"]["requeued_total"])
            self.assertEqual(seen, [0, 1])
            self.assertEqual(seen, sorted(seen))
            self.assertEqual(seen[-1], 1)


class KaizenPriorityRegressionTest(unittest.TestCase):
    """Regresión: métricas ausentes no deben desplazar la verificación P3 de la selección Kaizen."""

    REPO = Path(__file__).resolve().parents[2]
    COMPLETE = {"gcs_writes": 10, "gcs_writes_skipped": 190, "requeued_tasks": 0, "avg_queue_wait_seconds": 3.5}

    def _flow_priority(self, flow_metrics):
        cands = kaizen.discover_kaizen_candidates(self.REPO, flow_metrics=flow_metrics)
        flow = next(c for c in cands if c["candidate_id"] == "kaizen-worker-flow-health")
        return flow["priority"], cands

    def _picks(self, cands, n=6):
        hist, seq = {"runs": []}, []
        for _ in range(n):
            pick = kaizen._select_candidate(cands, hist)["candidate_id"]
            seq.append(pick)
            hist["runs"].append({"candidate_id": pick})
        return seq

    def test_only_missing_metrics_keep_base_priority_70(self):
        prio, _ = self._flow_priority(None)
        self.assertEqual(prio, 70)
        flow = kaizen._audit_worker_flow_health(None)
        self.assertIn("metric_missing", flow["alerts"])  # still explicit

    def test_p3_verification_participates_in_selection_when_metrics_missing(self):
        _, cands = self._flow_priority(None)
        self.assertIn("kaizen-deliverables-p3-verify", self._picks(cands))

    def test_complete_metrics_without_alerts_keep_base_priority_70(self):
        prio, cands = self._flow_priority(self.COMPLETE)
        self.assertEqual(prio, 70)
        self.assertIn("kaizen-deliverables-p3-verify", self._picks(cands))

    def test_each_real_operational_alert_raises_priority_to_95(self):
        cases = {
            "elevated_requeued_tasks": {"gcs_writes": 1, "gcs_writes_skipped": 1, "requeued_tasks": 9, "avg_queue_wait_seconds": 1.0},
            "high_queue_wait_seconds": {"gcs_writes": 1, "gcs_writes_skipped": 1, "requeued_tasks": 0, "avg_queue_wait_seconds": 40.0},
            "low_gcs_write_skip_ratio": {"gcs_writes": 90, "gcs_writes_skipped": 10, "requeued_tasks": 0, "avg_queue_wait_seconds": 1.0},
        }
        for alert, fm in cases.items():
            with self.subTest(alert=alert):
                self.assertIn(alert, kaizen._audit_worker_flow_health(fm)["alerts"])
                prio, _ = self._flow_priority(fm)
                self.assertEqual(prio, 95)

    def test_real_alert_with_missing_metric_keeps_metric_missing_and_priority_95(self):
        fm = {"gcs_writes": 1, "gcs_writes_skipped": 1, "requeued_tasks": 9}  # wait missing
        flow = kaizen._audit_worker_flow_health(fm)
        self.assertIn("metric_missing", flow["alerts"])
        self.assertIn("elevated_requeued_tasks", flow["alerts"])
        prio, _ = self._flow_priority(fm)
        self.assertEqual(prio, 95)

    def test_real_alert_with_complete_metrics_ranks_flow_first(self):
        fm = {"gcs_writes": 1, "gcs_writes_skipped": 1, "requeued_tasks": 9, "avg_queue_wait_seconds": 1.0}
        _, cands = self._flow_priority(fm)
        self.assertEqual(self._picks(cands, n=1), ["kaizen-worker-flow-health"])




class _TimedExecutor(worker.LocalTaskExecutor):
    """Executor that performs one bounded subprocess via the injected fake runner."""

    def execute(self, task):
        self._run_subprocess_bounded(["fake-cli"], timeout=5)
        return {
            "status": "completed",
            "executor_used": "codex",
            "exit_code": 0,
            "output": "ok",
            "stderr": "",
            "error": None,
            "result_sha256": "digest",
        }


class A3WorkerTraceabilityTest(unittest.TestCase):
    def _client(self, posts, executor):
        client = worker.OutboundWorkerClient(
            "https://example.invalid",
            "wrk",
            worker_id="lenovo-x-slot-2",
            slot_index=2,
            executor=executor,
            memory_probe=lambda: 4096,
        )
        client._get_executors = lambda: (["codex"], {"host": "h"})
        client._capabilities_payload = lambda caps, **kwargs: {}

        def fake_post(path, body, timeout=20.0):
            posts.append((path, body))
            if path == "/api/worker/poll":
                return {
                    "ok": True,
                    "task": {"task_id": "T-1", "agent": "codex", "attempt": 2, "lease_id": "lease_abc", "timeout_seconds": 5},
                    "requeued": [{"task_id": "T-0", "previous_worker_id": "w-old", "previous_lease_id": "lease_old", "attempt": 1}],
                }
            return {"ok": True}

        client._post_json = fake_post
        return client

    def test_claim_report_and_timing_carry_slot_and_worker_id(self):
        posts = []
        executor = _TimedExecutor(runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr=""))
        client = self._client(posts, executor)
        with self.assertLogs(level="INFO") as cm:
            result = client.run_once()
        self.assertTrue(result["polled"])
        self.assertEqual(result["task_id"], "T-1")

        text = "\n".join(cm.output)
        self.assertIn("lenovo-x-slot-2", text)
        self.assertIn("slot=2", text)
        self.assertIn("claimed task T-1", text)
        self.assertIn("reported task T-1", text)
        self.assertIn("lease_id=lease_abc", text)
        self.assertIn("observed lease-expired requeue during poll: task=T-0 previous_worker=w-old previous_lease=lease_old", text)

        timing = [line for line in cm.output if "timing prep_s=" in line]
        self.assertEqual(len(timing), 1)
        self.assertIn("subprocess_s=", timing[0])
        self.assertNotIn("subprocess_s=None", timing[0])
        self.assertIn("kill_s=None", timing[0])  # fake runner completes; no kill phase
        self.assertNotIn("report_s=None", timing[0])
        self.assertIn("T-1", timing[0])

    def test_result_payload_protocol_is_unchanged_by_timing(self):
        posts = []
        executor = _TimedExecutor(runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr=""))
        client = self._client(posts, executor)
        with self.assertLogs(level="INFO"):
            client.run_once()
        result_bodies = [body for path, body in posts if path == "/api/worker/result"]
        self.assertEqual(len(result_bodies), 1)
        allowed = {"worker_id", "task_id", "lease_id", "status", "executor_used", "exit_code",
                   "output", "stderr", "error", "result_sha256"}
        self.assertLessEqual(set(result_bodies[0]), allowed)

    def test_subprocess_and_kill_phases_are_measured_on_real_timeout(self):
        executor = worker.LocalTaskExecutor()
        worker._timing_begin()
        try:
            with self.assertRaises(subprocess.TimeoutExpired):
                executor._run_subprocess_bounded(
                    [sys.executable, "-c", "import time; time.sleep(30)"], timeout=1,
                )
            data = worker._timing_data()
        finally:
            worker._TASK_TIMING.data = None
        self.assertIsNotNone(data["first_sub_start"])
        self.assertIsNotNone(data["subprocess_s"])
        self.assertGreaterEqual(data["subprocess_s"], 1.0)
        self.assertIsNotNone(data["kill_s"])
        self.assertLess(data["kill_s"], 10.0)

    def test_timing_is_absent_outside_a_task_and_never_raises(self):
        worker._TASK_TIMING.data = None
        executor = worker.LocalTaskExecutor(
            runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr=""),
        )
        out = executor._run_subprocess_bounded(["fake"], timeout=5)
        self.assertEqual(out.stdout, "ok")
        self.assertIsNone(worker._timing_data())


if __name__ == "__main__":
    unittest.main()
