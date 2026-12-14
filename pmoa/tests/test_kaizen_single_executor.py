"""P0b: Kaizen persistence and concurrency. Lenovo is the single executor.

Covers: serialized cycles inside the process, read-back verification of the run record,
and queued (not locally executed) Kaizen commands while no mission worker is online.
"""
import json
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from pmoa import jarvis_kaizen as kaizen
from pmoa import jarvis_mission
from pmoa import jarvis_server


CANDIDATE = {
    "candidate_id": "kaizen-fake-candidate",
    "title": "fake",
    "hypothesis": "fake",
    "requires_llm": False,
    "priority": 70,
    "baseline": {"value": 1},
}


def _fake_candidates(*args, **kwargs):
    return {c["candidate_id"]: {"raw": c, "prio": c["priority"]} for c in [CANDIDATE]} \
        if False else [dict(CANDIDATE)]


class KaizenSerializationTest(unittest.TestCase):
    def test_two_concurrent_cycles_do_not_overlap_and_both_persist(self):
        with TemporaryDirectory() as tmp:
            history = Path(tmp) / "kaizen_history.json"
            intervals = []
            lock = threading.Lock()

            def slow_execute(*args, **kwargs):
                start = time.monotonic()
                time.sleep(0.2)
                end = time.monotonic()
                with lock:
                    intervals.append((start, end))
                return {"ok": True}

            with mock.patch.object(kaizen, "discover_kaizen_candidates", side_effect=_fake_candidates), \
                 mock.patch.object(kaizen, "_execute_candidate", side_effect=slow_execute):
                results = []

                def run():
                    results.append(kaizen.run_kaizen_cycle(
                        Path(tmp), history_file=history, force=True, now_ts=time.time(),
                    ))

                threads = [threading.Thread(target=run) for _ in range(2)]
                for t in threads:
                    t.start()
                for t in threads:
                    t.join(timeout=10)

            self.assertEqual(len(intervals), 2)
            (a_start, a_end), (b_start, b_end) = sorted(intervals)
            self.assertLessEqual(a_end, b_start + 1e-3, "cycles overlapped: lock not held")
            stored = json.loads(history.read_text(encoding="utf-8"))["runs"]
            self.assertEqual(len(stored), 2, "a concurrent cycle lost its history record")
            self.assertEqual(len({r["run_id"] for r in stored}), 2)


class RunRecordVerificationTest(unittest.TestCase):
    def test_real_run_is_verified_by_read_back(self):
        with TemporaryDirectory() as tmp:
            history = Path(tmp) / "kaizen_history.json"
            with mock.patch.object(kaizen, "discover_kaizen_candidates", side_effect=_fake_candidates), \
                 mock.patch.object(kaizen, "_execute_candidate", return_value={"ok": True}):
                out = kaizen.run_kaizen_cycle(Path(tmp), history_file=history, force=True, now_ts=time.time())
            self.assertTrue(out["executed"])
            self.assertIs(out["run"]["verification_passed"], True)
            stored = json.loads(history.read_text(encoding="utf-8"))["runs"][-1]
            self.assertIs(stored["verification_passed"], True)
            self.assertEqual(stored["run_id"], out["run"]["run_id"])

    def test_dry_run_is_not_persisted_and_not_marked_verified(self):
        with TemporaryDirectory() as tmp:
            history = Path(tmp) / "kaizen_history.json"
            with mock.patch.object(kaizen, "discover_kaizen_candidates", side_effect=_fake_candidates), \
                 mock.patch.object(kaizen, "_execute_candidate", return_value={"ok": True}):
                out = kaizen.run_kaizen_cycle(
                    Path(tmp), history_file=history, force=True, dry_run=True, now_ts=time.time(),
                )
            self.assertTrue(out["executed"])
            self.assertIsNone(out["run"]["verification_passed"])
            self.assertFalse(history.exists(), "dry run must not write the history file")


ENV = {
    "JARVIS_ACCESS_TOKEN": "master-passcode-test",
    "JARVIS_MCP_TOKEN": "dedicated-mcp-token-test",
    "JARVIS_WORKER_TOKEN": "dedicated-worker-token-test",
    "JARVIS_SIGNING_SECRET": "signing-secret-test-1234567890",
    "JARVIS_PUBLIC_URL": "https://jarvis.example.test",
}


class SingleExecutorRoutingTest(unittest.TestCase):
    def _app(self, tmp):
        tmp = Path(tmp)
        return jarvis_server.JarvisApp(
            env=ENV,
            state_file=tmp / "s.json",
            memory_file=tmp / "m.json",
            relay_file=tmp / "r.json",
            mcp_clock=lambda: 5000.0,
        )

    def test_kaizen_without_worker_is_queued_and_never_run_on_server(self):
        with TemporaryDirectory() as tmp:
            app = self._app(tmp)
            with mock.patch.object(jarvis_mission, "execute_mission_command",
                                   side_effect=AssertionError("must not run locally")):
                code1, body1 = app.handle_mission_run({"command": "kaizen_tick"})
                code2, body2 = app.handle_mission_run({"command": "kaizen_tick"})
            self.assertEqual(code1, 202)
            self.assertEqual(body1["status"], "queued_pending_worker")
            self.assertIsNone(body1["executed_via"])
            # Dedup: a second request while the first is still pending does not create another task.
            self.assertEqual(code2, 202)
            task_id_1 = body1["dispatch"].get("task", {}).get("task_id")
            task_id_2 = body2["dispatch"].get("task", {}).get("task_id")
            self.assertIsNotNone(task_id_1)
            self.assertEqual(task_id_1, task_id_2)
            tasks = app.mcp_gateway.relay.read(max_age=0.0)["tasks"]
            pending = [t for t in tasks.values() if t.get("status") in ("queued", "running")]
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["agent"], "mission_ops")
            self.assertEqual(pending[0]["status"], "queued")

    def test_kaizen_local_mode_is_rejected(self):
        with TemporaryDirectory() as tmp:
            app = self._app(tmp)
            code, body = app.handle_mission_run({"command": "kaizen_dry_run", "mode": "local"})
            self.assertEqual(code, 409)
            self.assertEqual(body["error"], "single_executor_required")

    def test_non_kaizen_commands_keep_local_behaviour(self):
        with TemporaryDirectory() as tmp:
            app = self._app(tmp)
            with mock.patch.object(jarvis_mission, "execute_mission_command", return_value={"ok": True}) as ex:
                code, body = app.handle_mission_run({"command": "mission_status"})
            self.assertEqual(code, 200)
            self.assertEqual(body["executed_via"], "local_controller")
            ex.assert_called_once()


if __name__ == "__main__":
    unittest.main()
