from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.request import ProxyHandler, Request, build_opener

from pmoa import jarvis_local_worker as worker
from pmoa import jarvis_server


class FakeResponse:
    def __init__(self, payload, status=200):
        self.status = status
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeLoopbackOpener:
    def __init__(self):
        self.requests = []

    def open(self, req, timeout=5):
        self.requests.append(req.full_url)
        if req.full_url.endswith("/api/tags"):
            return FakeResponse({"models": [{"name": "qwen2.5:1.5b"}]})
        if req.full_url.endswith("/api/generate"):
            return FakeResponse({"response": "ollama-ok", "eval_count": 12})
        raise AssertionError(f"Unexpected URL: {req.full_url}")


class JarvisLocalWorkerTest(unittest.TestCase):
    def test_sanitized_subprocess_env_removes_secrets(self):
        clean = worker.sanitized_subprocess_env({
            "PATH": "/bin",
            "JARVIS_WORKER_TOKEN": "secret-w",
            "JARVIS_MCP_TOKEN": "secret-m",
            "JARVIS_TELEGRAM_BOT_TOKEN": "12345:tg-secret",
            "JARVIS_TELEGRAM_WEBHOOK_SECRET": "tg-wh",
            "GEMINI_API_KEY": "paid-key",
            "OPENAI_API_KEY": "paid-oai",
        })
        self.assertEqual(clean["PATH"], "/bin")
        for key in (
            "JARVIS_WORKER_TOKEN",
            "JARVIS_MCP_TOKEN",
            "JARVIS_TELEGRAM_BOT_TOKEN",
            "JARVIS_TELEGRAM_WEBHOOK_SECRET",
            "GEMINI_API_KEY",
            "OPENAI_API_KEY",
        ):
            self.assertNotIn(key, clean)

    def test_safe_working_dir_blocks_traversal(self):
        resolved = worker.resolve_safe_cwd("pmoa", worker.REPO_ROOT)
        self.assertEqual(resolved, (worker.REPO_ROOT / "pmoa").resolve())
        with self.assertRaises(ValueError):
            worker.resolve_safe_cwd("../outside", worker.REPO_ROOT)

    def test_executors_and_repo_readonly_allowlist(self):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append((cmd, kwargs))
            return subprocess.CompletedProcess(cmd, 0, stdout="ok-out\n", stderr="")

        executor = worker.LocalTaskExecutor(
            repo_root=worker.REPO_ROOT,
            loopback_opener=FakeLoopbackOpener(),
            runner=fake_run,
        )

        # Reject non-allowlisted repo_readonly command
        bad = executor.execute({"task_id": "T1", "agent": "repo_readonly", "prompt": "rm -rf /"})
        self.assertEqual(bad["status"], "failed")
        self.assertIn("unsupported_repo_readonly_command", bad["error"])

        # Allowlisted repo_readonly command executes with shell=False (default)
        good = executor.execute({"task_id": "T2", "agent": "repo_readonly", "prompt": "git_status"})
        self.assertEqual(good["status"], "completed")
        self.assertEqual(calls[-1][0], ["git", "status", "-sb"])

        # Ollama local loopback execution
        ol = executor.execute({"task_id": "T3", "agent": "ollama", "prompt": "Hola"})
        self.assertEqual(ol["status"], "completed")
        self.assertEqual(ol["output"], "ollama-ok")

        # Codex execution via stdin
        cx = executor.execute({"task_id": "T4", "agent": "codex", "prompt": "Responde OK"})
        if "codex" in worker.detect_executors(loopback_opener=FakeLoopbackOpener())[0]:
            self.assertEqual(cx["status"], "completed")
            self.assertEqual(calls[-1][1]["input"], "Responde OK")

    def test_agy_zero_exit_with_denied_command_is_failure(self):
        for agent in ("gemini", "claude"):
            with self.subTest(agent=agent):
                executor = worker.LocalTaskExecutor(
                    runner=lambda cmd, **kw: subprocess.CompletedProcess(
                        cmd, 0, stdout="", stderr='jetski: no output produced; command permission auto-denied'
                    )
                )
                result = executor._run_agy("T-denied", agent, "test", "agy", worker.REPO_ROOT, 10)
                self.assertEqual(result["status"], "failed")
                self.assertEqual(result["error"], "agy_no_output_or_permission_denied")

    def test_agy_successful_response_remains_completed(self):
        executor = worker.LocalTaskExecutor(
            runner=lambda cmd, **kw: subprocess.CompletedProcess(
                cmd, 0, stdout="ok", stderr=""
            )
        )
        result = executor._run_agy("T-ok", "claude", "test", "agy", worker.REPO_ROOT, 10)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["output"], "ok")

    def test_outbound_worker_end_to_end_with_jarvis_server(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tmp_path = Path(tmp.name)
        env = {
            "JARVIS_ACCESS_TOKEN": "pass-123",
            "JARVIS_MCP_TOKEN": "mcp-tok-123",
            "JARVIS_WORKER_TOKEN": "wrk-tok-123",
            "JARVIS_SIGNING_SECRET": "sig-secret-1234567890",
        }
        app = jarvis_server.JarvisApp(
            env=env,
            state_file=tmp_path / "state.json",
            memory_file=tmp_path / "memory.json",
            relay_file=tmp_path / "relay.json",
        )
        server = ThreadingHTTPServer(("127.0.0.1", 0), jarvis_server.make_handler(app))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"

        direct_opener = build_opener(ProxyHandler({}))
        executor = worker.LocalTaskExecutor(
            repo_root=worker.REPO_ROOT,
            loopback_opener=FakeLoopbackOpener(),
            runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="mocked", stderr=""),
        )
        client = worker.OutboundWorkerClient(
            base,
            env["JARVIS_WORKER_TOKEN"],
            worker_id="lenovo-unit",
            executor=executor,
            opener=direct_opener,
        )
        hb = client.send_heartbeat("idle")
        self.assertTrue(hb["ok"])

        # Enqueue an Ollama task via MCP without waiting
        req = Request(
            f"{base}/mcp",
            data=json.dumps({
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "jarvis_dispatch_task", "arguments": {"agent": "ollama", "prompt": "ping", "wait_seconds": 0}},
            }).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {env['JARVIS_MCP_TOKEN']}"},
            method="POST",
        )
        with direct_opener.open(req, timeout=5) as resp:
            task_id = json.loads(resp.read().decode("utf-8"))["result"]["structuredContent"]["task"]["task_id"]

        # Worker polls, executes, and reports back
        once = client.run_once()
        self.assertEqual(once["task_id"], task_id)
        self.assertEqual(once["outcome"]["output"], "ollama-ok")
        self.assertLess(client.next_sleep_seconds(), worker.DEFAULT_IDLE_INTERVAL_S)

    def test_keepalive_heartbeat_backoff_watchdog_and_codex_empty(self):
        import time

        # Empty codex stdout with rc=0 must fail
        executor_empty = worker.LocalTaskExecutor(
            repo_root=worker.REPO_ROOT,
            loopback_opener=FakeLoopbackOpener(),
            runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="   ", stderr=""),
        )
        res_empty = executor_empty._run_codex("T-empty", "ping", "codex", worker.REPO_ROOT, 10)
        self.assertEqual(res_empty["status"], "failed")
        self.assertEqual(res_empty["error"], "codex_empty_output")

        # Keepalive fires during a task taking longer than keepalive_interval
        heartbeats = []

        class SlowExecutor(worker.LocalTaskExecutor):
            def execute(self, task):
                time.sleep(0.18)
                return {
                    "status": "completed",
                    "executor_used": "system_info",
                    "exit_code": 0,
                    "output": "slow-ok",
                    "stderr": "",
                    "error": None,
                    "result_sha256": "abc",
                }

        client = worker.OutboundWorkerClient(
            "https://example.invalid",
            "wrk",
            executor=SlowExecutor(loopback_opener=FakeLoopbackOpener()),
            keepalive_interval=0.05,
            watchdog_timeout=1.0,
        )
        client.send_heartbeat = lambda status="idle": heartbeats.append(status) or {"ok": True}
        out = client._run_with_keepalive({"task_id": "TASK-SLOW"})
        self.assertEqual(out["output"], "slow-ok")
        self.assertGreaterEqual(len(heartbeats), 2)
        self.assertTrue(all(h == "running:TASK-SLOW" for h in heartbeats))

        # Backoff grows on failures and watchdog detects stalls
        client._consecutive_failures = 3
        self.assertEqual(client.next_sleep_seconds(), 8.0)
        self.assertTrue(client.check_watchdog(now_ts=client._last_loop_ts + 0.5))
        self.assertFalse(client.check_watchdog(now_ts=client._last_loop_ts + 2.0))

    def _start_test_server(self, *, mcp_clock=None):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tmp_path = Path(tmp.name)
        env = {
            "JARVIS_ACCESS_TOKEN": "pass-182",
            "JARVIS_MCP_TOKEN": "mcp-tok-182",
            "JARVIS_WORKER_TOKEN": "wrk-tok-182",
            "JARVIS_SIGNING_SECRET": "sig-secret-182-1234567890",
        }
        app_kwargs = {}
        if mcp_clock is not None:
            app_kwargs["mcp_clock"] = mcp_clock
        app = jarvis_server.JarvisApp(
            env=env,
            state_file=tmp_path / "state.json",
            memory_file=tmp_path / "memory.json",
            relay_file=tmp_path / "relay.json",
            **app_kwargs,
        )
        server = ThreadingHTTPServer(("127.0.0.1", 0), jarvis_server.make_handler(app))
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        return env, base, build_opener(ProxyHandler({}))

    def _mcp_call(self, base, opener, token, name, arguments):
        req = Request(
            f"{base}/mcp",
            data=json.dumps({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            }).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
            method="POST",
        )
        with opener.open(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))["result"]["structuredContent"]

    def test_two_slots_execute_independent_tasks_in_real_parallel_overlap(self):
        env, base, opener = self._start_test_server()
        barrier = threading.Barrier(2, timeout=5.0)
        seen_tasks = []
        seen_lock = threading.Lock()

        class BarrierExecutor(worker.LocalTaskExecutor):
            def execute(self, task):
                with seen_lock:
                    seen_tasks.append((task["task_id"], task["worker_id"], task["lease_id"], task["prompt"]))
                # Proves both tasks are executing concurrently in wall-clock time.
                barrier.wait()
                return {
                    "status": "completed",
                    "executor_used": "system_info",
                    "exit_code": 0,
                    "output": f"parallel:{task['prompt']}",
                    "stderr": "",
                    "error": None,
                    "result_sha256": f"sha-{task['task_id']}",
                }

        pool = worker.MultiSlotWorkerPool(
            base,
            env["JARVIS_WORKER_TOKEN"],
            base_worker_id="lenovo-182",
            max_slots=2,
            executor_factory=lambda: BarrierExecutor(loopback_opener=FakeLoopbackOpener()),
            opener_factory=lambda: build_opener(ProxyHandler({})),
            idle_interval=0.05,
            burst_interval=0.05,
            min_free_ram_mb=2048,
            memory_probe=lambda: 5500,
        )
        t1 = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_dispatch_task", {
            "agent": "system_info", "prompt": "job-alpha", "wait_seconds": 0,
        })["task"]["task_id"]
        t2 = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_dispatch_task", {
            "agent": "system_info", "prompt": "job-beta", "wait_seconds": 0,
        })["task"]["task_id"]

        pool_thread = threading.Thread(target=pool.run_forever, daemon=True)
        pool_thread.start()
        try:
            import time
            deadline = time.time() + 5.0
            while time.time() < deadline:
                r1 = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_get_task", {"task_id": t1})["task"]
                r2 = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_get_task", {"task_id": t2})["task"]
                if r1["status"] == "completed" and r2["status"] == "completed":
                    break
                time.sleep(0.05)
        finally:
            pool.stop()
            pool_thread.join(timeout=2.0)

        self.assertEqual(r1["status"], "completed")
        self.assertEqual(r2["status"], "completed")
        self.assertEqual(len(seen_tasks), 2)
        self.assertEqual({row[1] for row in seen_tasks}, {"lenovo-182-slot-1", "lenovo-182-slot-2"})
        self.assertEqual(len({row[2] for row in seen_tasks}), 2)

    def test_heartbeat_stays_online_during_long_task_while_second_slot_works(self):
        env, base, opener = self._start_test_server()
        long_started = threading.Event()
        release_long = threading.Event()

        class MixedExecutor(worker.LocalTaskExecutor):
            def execute(self, task):
                if task["prompt"] == "long-job":
                    long_started.set()
                    self.assert_true = release_long.wait(timeout=5.0)
                    return {
                        "status": "completed",
                        "executor_used": "system_info",
                        "exit_code": 0,
                        "output": "long-done",
                        "stderr": "",
                        "error": None,
                        "result_sha256": "sha-long",
                    }
                return {
                    "status": "completed",
                    "executor_used": "system_info",
                    "exit_code": 0,
                    "output": "fast-done",
                    "stderr": "",
                    "error": None,
                    "result_sha256": "sha-fast",
                }

        pool = worker.MultiSlotWorkerPool(
            base,
            env["JARVIS_WORKER_TOKEN"],
            base_worker_id="lenovo-hb",
            max_slots=2,
            executor_factory=lambda: MixedExecutor(loopback_opener=FakeLoopbackOpener()),
            opener_factory=lambda: build_opener(ProxyHandler({})),
            idle_interval=0.05,
            burst_interval=0.05,
            keepalive_interval=0.05,
            min_free_ram_mb=2048,
            memory_probe=lambda: 5000,
        )
        t_long = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_dispatch_task", {
            "agent": "system_info", "prompt": "long-job", "wait_seconds": 0,
        })["task"]["task_id"]

        pool_thread = threading.Thread(target=pool.run_forever, daemon=True)
        pool_thread.start()
        try:
            self.assertTrue(long_started.wait(timeout=4.0))
            import time
            time.sleep(0.15)
            # While long-job runs on one slot, heartbeat stays online and second job finishes on other slot.
            t_fast = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_dispatch_task", {
                "agent": "system_info", "prompt": "fast-job", "wait_seconds": 3,
            })
            self.assertTrue(t_fast["completed"])
            self.assertEqual(t_fast["task"]["output"], "fast-done")
            workers = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_list_workers", {})["workers"]
            by_id = {w["worker_id"]: w for w in workers}
            self.assertTrue(by_id["lenovo-hb-slot-1"]["online"])
            self.assertTrue(by_id["lenovo-hb-slot-2"]["online"])
            long_owner = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_get_task", {"task_id": t_long})["task"]["worker_id"]
            self.assertEqual(by_id[long_owner]["status"], f"running:{t_long}")
            self.assertNotEqual(long_owner, t_fast["task"]["worker_id"])
            release_long.set()
            deadline = time.time() + 4.0
            while time.time() < deadline:
                cur = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_get_task", {"task_id": t_long})["task"]
                if cur["status"] == "completed":
                    break
                time.sleep(0.05)
            self.assertEqual(cur["status"], "completed")
        finally:
            release_long.set()
            pool.stop()
            pool_thread.join(timeout=2.0)

    def test_second_slot_rejected_under_memory_pressure_below_2gb(self):
        env, base, opener = self._start_test_server()
        avail_mb = [1536]  # Below 2048 MiB threshold

        class InstantExecutor(worker.LocalTaskExecutor):
            def execute(self, task):
                return {
                    "status": "completed",
                    "executor_used": "system_info",
                    "exit_code": 0,
                    "output": f"done:{task['prompt']}",
                    "stderr": "",
                    "error": None,
                    "result_sha256": f"sha-{task['task_id']}",
                }

        pool = worker.MultiSlotWorkerPool(
            base,
            env["JARVIS_WORKER_TOKEN"],
            base_worker_id="lenovo-ram",
            max_slots=2,
            executor_factory=lambda: InstantExecutor(loopback_opener=FakeLoopbackOpener()),
            opener_factory=lambda: build_opener(ProxyHandler({})),
            min_free_ram_mb=2048,
            memory_probe=lambda: avail_mb[0],
        )
        t1 = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_dispatch_task", {
            "agent": "system_info", "prompt": "first", "wait_seconds": 0,
        })["task"]["task_id"]
        t2 = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_dispatch_task", {
            "agent": "system_info", "prompt": "second", "wait_seconds": 0,
        })["task"]["task_id"]

        # Slot 1 executes t1; Slot 2 must reject under 1536 MiB free RAM pressure.
        r_slot1 = pool.clients[0].run_once()
        r_slot2 = pool.clients[1].run_once()
        self.assertEqual(r_slot1["task_id"], t1)
        self.assertIsNone(r_slot2["task_id"])
        self.assertFalse(r_slot2["polled"])
        self.assertTrue(r_slot2["memory_guarded"])

        state_t2 = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_get_task", {"task_id": t2})["task"]
        self.assertEqual(state_t2["status"], "queued")
        workers = {w["worker_id"]: w for w in self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_list_workers", {})["workers"]}
        self.assertEqual(workers["lenovo-ram-slot-2"]["status"], "memory_guarded")
        self.assertEqual(workers["lenovo-ram-slot-2"]["capabilities"]["available_ram_mb"], 1536)

        # Once RAM rises above 2048 MiB, Slot 2 picks up t2 cleanly.
        avail_mb[0] = 4096
        r_slot2_recovered = pool.clients[1].run_once()
        self.assertEqual(r_slot2_recovered["task_id"], t2)
        self.assertEqual(r_slot2_recovered["outcome"]["status"], "completed")

    def test_get_available_memory_mb_and_fail_closed_guard(self):
        avail = worker.get_available_memory_mb()
        self.assertIsInstance(avail, int)
        self.assertGreater(avail, 0)

        env, base, opener = self._start_test_server()
        self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_dispatch_task", {
            "agent": "system_info", "prompt": "held-task", "wait_seconds": 0,
        })
        slot2 = worker.OutboundWorkerClient(
            base,
            env["JARVIS_WORKER_TOKEN"],
            worker_id="lenovo-failclosed-slot-2",
            slot_index=2,
            min_free_ram_mb=2048,
            memory_probe=lambda: None,
            opener=opener,
        )
        res = slot2.run_once()
        self.assertTrue(res["memory_guarded"])
        self.assertFalse(res["polled"])

    def test_keepalive_advances_heartbeat_and_lease_during_long_running_task(self):
        import time

        clock_now = [1000.0]
        env, base, opener = self._start_test_server(mcp_clock=lambda: clock_now[0])
        long_entered = threading.Event()
        release_long = threading.Event()

        class BlockingExecutor(worker.LocalTaskExecutor):
            def execute(self, task):
                if task["prompt"] == "long-ka":
                    long_entered.set()
                    release_long.wait(timeout=6.0)
                    return {
                        "status": "completed",
                        "executor_used": "system_info",
                        "exit_code": 0,
                        "output": "long-ka-done",
                        "stderr": "",
                        "error": None,
                        "result_sha256": "sha-long-ka",
                    }
                return {
                    "status": "completed",
                    "executor_used": "system_info",
                    "exit_code": 0,
                    "output": "other-done",
                    "stderr": "",
                    "error": None,
                    "result_sha256": "sha-other",
                }

        pool = worker.MultiSlotWorkerPool(
            base,
            env["JARVIS_WORKER_TOKEN"],
            base_worker_id="lenovo-ka",
            max_slots=2,
            executor_factory=lambda: BlockingExecutor(loopback_opener=FakeLoopbackOpener()),
            opener_factory=lambda: build_opener(ProxyHandler({})),
            idle_interval=0.04,
            burst_interval=0.04,
            keepalive_interval=0.04,
            min_free_ram_mb=2048,
            memory_probe=lambda: 5000,
        )

        # Record baseline heartbeats for both slots before starting the long blocking task.
        pool.send_heartbeats("idle")
        pre_workers = {
            w["worker_id"]: w
            for w in self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_list_workers", {})["workers"]
        }
        self.assertEqual(pre_workers["lenovo-ka-slot-1"]["last_heartbeat_ts"], 1000.0)
        self.assertEqual(pre_workers["lenovo-ka-slot-2"]["last_heartbeat_ts"], 1000.0)

        clock_now[0] = 1010.0
        t_long = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_dispatch_task", {
            "agent": "system_info",
            "prompt": "long-ka",
            "timeout_seconds": 30,
            "wait_seconds": 0,
        })["task"]["task_id"]

        pool_thread = threading.Thread(target=pool.run_forever, daemon=True)
        pool_thread.start()
        try:
            self.assertTrue(long_entered.wait(timeout=4.0))
            cur_task = self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_get_task", {"task_id": t_long})["task"]
            self.assertEqual(cur_task["status"], "running")
            owner = cur_task["worker_id"]
            self.assertIn(owner, ("lenovo-ka-slot-1", "lenovo-ka-slot-2"))
            workers = {
                w["worker_id"]: w
                for w in self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_list_workers", {})["workers"]
            }
            prev_hb = workers[owner]["last_heartbeat_ts"]
            prev_lease = cur_task["leased_until_ts"]
            self.assertGreater(prev_hb, pre_workers[owner]["last_heartbeat_ts"])
            self.assertEqual(prev_lease, 1130.0)

            # Advance controlled server clock across 3 keepalive renewals (1150s > initial 1130s lease).
            for target_ts in (1060.0, 1105.0, 1150.0):
                clock_now[0] = target_ts
                deadline = time.time() + 2.0
                cur_hb = prev_hb
                cur_lease = prev_lease
                cur_worker = workers[owner]
                while time.time() < deadline:
                    cur_task = self._mcp_call(
                        base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_get_task", {"task_id": t_long}
                    )["task"]
                    workers = {
                        w["worker_id"]: w
                        for w in self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_list_workers", {})["workers"]
                    }
                    cur_worker = workers[owner]
                    cur_hb = cur_worker["last_heartbeat_ts"]
                    cur_lease = cur_task["leased_until_ts"]
                    if cur_hb >= target_ts and cur_lease >= target_ts + 90.0:
                        break
                    time.sleep(0.02)

                self.assertEqual(cur_task["status"], "running")
                self.assertEqual(cur_task["worker_id"], owner)
                self.assertTrue(cur_worker["online"])
                self.assertEqual(cur_worker["status"], f"running:{t_long}")
                self.assertGreater(cur_hb, prev_hb)
                self.assertGreater(cur_lease, prev_lease)
                prev_hb = cur_hb
                prev_lease = cur_lease

            release_long.set()
            deadline = time.time() + 4.0
            while time.time() < deadline:
                done_task = self._mcp_call(
                    base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_get_task", {"task_id": t_long}
                )["task"]
                if done_task["status"] == "completed":
                    break
                time.sleep(0.03)
            self.assertEqual(done_task["status"], "completed")
            self.assertEqual(done_task["output"], "long-ka-done")
        finally:
            release_long.set()
            pool.stop()
            pool_thread.join(timeout=2.0)

    def test_post_result_retry_on_transient_errors_and_no_retry_on_409(self):
        from urllib.error import HTTPError, URLError

        client = worker.OutboundWorkerClient("https://example.invalid", "wrk", worker_id="lenovo-retry")
        calls = []

        def flaky_post(path, body, timeout=20.0):
            calls.append((path, len(calls)))
            if len(calls) == 1:
                raise URLError("temp-network-glitch")
            if len(calls) == 2:
                raise HTTPError("https://example.invalid/api/worker/result", 503, "unavailable", None, io.BytesIO(b""))
            return {"ok": True, "task_id": body["task_id"]}

        client._post_json = flaky_post
        res = client._post_result_with_retry({"task_id": "T-RETRY"}, max_attempts=3, base_delay=0.01)
        self.assertTrue(res["ok"])
        self.assertEqual(len(calls), 3)

        conflict_calls = []

        def conflict_post(path, body, timeout=20.0):
            conflict_calls.append(path)
            raise HTTPError("https://example.invalid/api/worker/result", 409, "conflict", None, io.BytesIO(b""))

        client._post_json = conflict_post
        res_409 = client._post_result_with_retry({"task_id": "T-409"}, max_attempts=3, base_delay=0.01)
        self.assertFalse(res_409["ok"])
        self.assertTrue(res_409["conflict"])
        self.assertEqual(len(conflict_calls), 1)

    def test_shared_pool_burst_wakeup_wakes_idle_slot_immediately(self):
        import time

        env, base, opener = self._start_test_server()
        seen = []
        seen_lock = threading.Lock()

        class FastExecutor(worker.LocalTaskExecutor):
            def execute(self, task):
                with seen_lock:
                    seen.append(task["prompt"])
                time.sleep(0.1)
                return {
                    "status": "completed",
                    "executor_used": "system_info",
                    "exit_code": 0,
                    "output": f"ok:{task['prompt']}",
                    "stderr": "",
                    "error": None,
                    "result_sha256": f"sha-{task['task_id']}",
                }

        pool = worker.MultiSlotWorkerPool(
            base,
            env["JARVIS_WORKER_TOKEN"],
            base_worker_id="lenovo-wake",
            max_slots=2,
            executor_factory=lambda: FastExecutor(loopback_opener=FakeLoopbackOpener()),
            opener_factory=lambda: build_opener(ProxyHandler({})),
            idle_interval=0.15,
            burst_interval=0.05,
            min_free_ram_mb=2048,
            memory_probe=lambda: 5000,
        )
        # Put slot-2 into long idle sleep; slot-1 activity must wake slot-2 in < 2.5s
        pool.clients[1].idle_interval = 10.0

        pool_thread = threading.Thread(target=pool.run_forever, daemon=True)
        pool_thread.start()
        try:
            time.sleep(0.25)
            t0 = time.time()
            self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_dispatch_task", {
                "agent": "system_info", "prompt": "wake-1", "wait_seconds": 0,
            })
            self._mcp_call(base, opener, env["JARVIS_MCP_TOKEN"], "jarvis_dispatch_task", {
                "agent": "system_info", "prompt": "wake-2", "wait_seconds": 0,
            })
            deadline = time.time() + 2.5
            while time.time() < deadline:
                with seen_lock:
                    if len(seen) >= 2:
                        break
                time.sleep(0.05)
            elapsed = time.time() - t0
            self.assertEqual(set(seen), {"wake-1", "wake-2"})
            self.assertLess(elapsed, 2.5)
        finally:
            pool.stop()
            pool_thread.join(timeout=2.0)

    def test_executor_cache_reuses_probe_and_invalidates_on_failure(self):
        fake_loop = FakeLoopbackOpener()
        executor = worker.LocalTaskExecutor(
            repo_root=worker.REPO_ROOT,
            loopback_opener=fake_loop,
            runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr=""),
            executor_cache_ttl=30.0,
        )
        executor.get_executors()
        executor.get_executors()
        executor.execute({"task_id": "T-C1", "agent": "system_info", "prompt": "ping"})
        tags_calls = [u for u in fake_loop.requests if u.endswith("/api/tags")]
        self.assertEqual(len(tags_calls), 1)

        # Failing task invalidates cache so next probe refreshes /api/tags
        executor.execute({"task_id": "T-FAIL", "agent": "repo_readonly", "prompt": "disallowed"})
        executor.get_executors()
        tags_calls_after = [u for u in fake_loop.requests if u.endswith("/api/tags")]
        self.assertEqual(len(tags_calls_after), 2)

    def test_mission_ops_executor_validation_and_execution(self):
        executor = worker.LocalTaskExecutor(
            repo_root=worker.REPO_ROOT,
            loopback_opener=FakeLoopbackOpener(),
            runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr=""),
        )
        ex_list, caps = executor.get_executors()
        self.assertIn("mission_ops", ex_list)
        self.assertIn("mission_status", caps["mission_commands"])

        bad = executor.execute({"task_id": "T-BAD-M", "agent": "mission_ops", "prompt": "arbitrary shell"})
        self.assertEqual(bad["status"], "failed")
        self.assertIn("unsupported_mission_ops_command", bad["error"])

        with TemporaryDirectory() as tmpdir:
            iso_exec = worker.LocalTaskExecutor(
                repo_root=Path(tmpdir),
                loopback_opener=FakeLoopbackOpener(),
                runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr=""),
            )
            good = iso_exec.execute({"task_id": "T-GOOD-M", "agent": "mission_ops", "prompt": "mission_status"})
            self.assertEqual(good["status"], "completed")
            parsed = json.loads(good["output"])
            self.assertEqual(parsed["identity"], "JARVIS (COIPO)")

if __name__ == "__main__":
    unittest.main()
