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


if __name__ == "__main__":
    unittest.main()
