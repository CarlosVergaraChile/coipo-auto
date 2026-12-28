"""Tests for bounded relay pilot, real handler/persistence CAS, and context routing."""
import concurrent.futures
from http.server import ThreadingHTTPServer
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from pmoa import jarvis_context_routing as routing
from pmoa import jarvis_local_worker
from pmoa import jarvis_mcp
from pmoa import jarvis_server
from pmoa.jarvis_relay_pilot import enqueue_successor, seed_pilot, valid_parent_lease


def _sample_state(**overrides):
    base = {k: f"val_{k}" for k in routing.FIELDS}
    base.update(overrides)
    return base


def _live_ollama(now=1):
    return {"worker_id": "w", "status": "idle", "last_heartbeat_ts": now,
            "executors": ["ollama"],
            "capabilities": {"zero_extra_cost": True, "ollama_models": ["test"]}}


class TestRelay(unittest.TestCase):
    def setUp(self):
        self.p = dict(
            task_id="p",
            status="completed",
            exit_code=0,
            output="COIPO_RELAY_OK",
            relay_plan=dict(remaining=1, budget_verified=True, enabled=True),
        )
        self.s = {"tasks": {"p": self.p}, "workers": {"w": _live_ollama()}}

    def test_chain(self):
        k = enqueue_successor(self.s, self.p, 1)
        self.assertEqual(self.s["tasks"][k]["status"], "queued")
        self.assertEqual(enqueue_successor(self.s, self.p, 2), k)
        self.assertEqual(len(self.s["tasks"]), 2)
        self.assertIsNone(enqueue_successor(self.s, self.s["tasks"][k], 3))

    def test_fail_closed(self):
        for patch in (
            dict(status="failed"),
            dict(exit_code=1),
            dict(output="bad"),
            dict(relay_plan=dict(remaining=1, enabled=True)),
            dict(relay_plan=dict(remaining=0, enabled=True, budget_verified=True)),
        ):
            self.assertIsNone(enqueue_successor(self.s, self.p | patch, 1))

    def test_no_successor_without_current_eligible_telemetry(self):
        for workers in ({}, {"w": _live_ollama(-100)},
                        {"w": _live_ollama() | {"online": False}},
                        {"w": _live_ollama() | {"capabilities": {}}},
                        {"w": _live_ollama() | {"executors": ["repo_readonly"]}}):
            with self.subTest(workers=workers):
                p = self.p | {"relay_plan": self.p["relay_plan"] | {"require_live_provider": False}}
                state = {"tasks": {"p": p}, "workers": workers}
                self.assertIsNone(enqueue_successor(state, p, 1))
                self.assertEqual(len(state["tasks"]), 1)
                self.assertEqual(p["relay_blocked_reason"], "no_eligible_provider")

    def test_lease(self):
        t = dict(status="running", lease_id="l", worker_id="w", leased_until_ts=10)
        self.assertTrue(valid_parent_lease(t, "w", "l", 9))
        self.assertFalse(valid_parent_lease(t, "w", "", 9))
        self.assertFalse(valid_parent_lease(t, "w", "l", 10))
        self.assertFalse(valid_parent_lease(t, "x", "l", 9))
        self.assertFalse(valid_parent_lease(t | dict(status="queued"), "w", "l", 9))

    def test_seed_to_finish(self):
        s = {"workers": {"w": _live_ollama()}}
        with self.assertRaises(ValueError):
            seed_pilot(s, 0)
        k = seed_pilot(s, 0, authorized=True, local_executor_verified=True)
        self.assertEqual(seed_pilot(s, 1, authorized=True, local_executor_verified=True), k)
        p = s["tasks"][k]
        p.update(status="running", worker_id="w", lease_id="l", leased_until_ts=10)
        self.assertTrue(valid_parent_lease(p, "w", "l", 2))
        p.update(status="completed", exit_code=0, output="COIPO_RELAY_OK")
        child = enqueue_successor(s, p, 2)
        c = s["tasks"][child]
        c.update(status="running", worker_id="w2", lease_id="l2", leased_until_ts=20)
        self.assertTrue(valid_parent_lease(c, "w2", "l2", 3))
        c.update(status="completed", exit_code=0, output="COIPO_RELAY_DONE")
        self.assertIsNone(enqueue_successor(s, c, 3))
        self.assertEqual(len(s["tasks"]), 2)
        self.assertTrue(all(t["status"] == "completed" for t in s["tasks"].values()))


class TestContextRouting(unittest.TestCase):
    def test_minimal_tools_and_authorization(self):
        p = dict(
            id="codex",
            available=True,
            zero_extra_cost=True,
            capabilities=["repo_read", "sandbox_test", "web_read"],
            fresh_session=True,
            quota_remaining_pct=80,
        )
        self.assertEqual(
            routing.select("code", [p], ["repo_read", "sandbox_test", "web_read"]),
            dict(
                provider="codex",
                tools=["repo_read", "sandbox_test"],
                fresh_session=True,
                switch="AUTO",
            ),
        )
        self.assertIsNone(routing.select("code", [p], ["repo_read"]))
        with self.assertRaises(ValueError):
            routing.select("unknown_class", [p], [])

    def test_switches_off_auto_on_and_fallback(self):
        a = dict(id="a", available=True, zero_extra_cost=True, capabilities=[], quota_remaining_pct=80)
        b = dict(id="b", available=True, zero_extra_cost=True, capabilities=[], quota_remaining_pct=80)
        self.assertEqual(routing.select("analysis", [a, b], [], switches={"a": "OFF"})["provider"], "b")
        self.assertEqual(routing.select("analysis", [a, b], [], switches={"b": "ON"})["provider"], "b")
        self.assertIsNone(routing.select("analysis", [a, b], [], switches={"a": "BOGUS", "b": "OFF"}))
        self.assertIsNone(routing.select("analysis", [b | dict(zero_extra_cost=None)], []))

    def test_unknown_or_invalid_metered_quota_fails_closed(self):
        for provider in ("codex", "gemini", "claude", "unclassified"):
            p = dict(id=provider, available=True, zero_extra_cost=True, capabilities=[])
            for value in (None, True, "90", float("nan"), float("inf"), -1, 101, 9):
                with self.subTest(provider=provider, quota=value):
                    self.assertIsNone(routing.select("analysis", [p | {"quota_remaining_pct": value}], [],
                                                       switches={provider: "ON"}))
            self.assertIsNotNone(routing.select("analysis", [p | {"quota_remaining_pct": 10}], []))
        local = dict(id="ollama", available=True, zero_extra_cost=True, capabilities=[])
        self.assertIsNotNone(routing.select("analysis", [local], []))

    def test_unknown_quota_on_other_worker_cannot_be_masked(self):
        w1 = _live_ollama() | {"executors": ["codex"], "capabilities": {
            "zero_extra_cost": True, "provider_quotas": {"codex": {"remaining_pct": 80}}}}
        w2 = _live_ollama() | {"worker_id": "w2", "executors": ["codex"],
                              "capabilities": {"zero_extra_cost": True}}
        profiles = routing.profiles_from_workers({"workers": [w1, w2]}, now_ts=1)
        self.assertIsNone(routing.select("code", profiles, ["repo_read", "sandbox_test"]))
        profiles = routing.profiles_from_workers({"workers": [w1]}, now_ts=1)
        self.assertEqual(routing.select("code", profiles, ["repo_read", "sandbox_test"])["provider"], "codex")

    def test_rollover_thresholds(self):
        self.assertFalse(routing.rollover(69, 100))
        self.assertTrue(routing.rollover(70, 100))
        self.assertFalse(routing.rollover(None, None))
        self.assertFalse(routing.rollover(-1, 100))
        self.assertTrue(routing.rollover(None, None, boundary=True))
        self.assertTrue(routing.rollover(None, None, context_failure=True))

    def test_checkpoint_integrity_and_secret_rejection(self):
        st = _sample_state()
        cp = routing.checkpoint(st)
        self.assertEqual(routing.resume(cp, dict(id="gemini", fresh_session=True))["mode"], "fresh_session")
        self.assertEqual(routing.resume(cp, dict(id="chatgpt"))["mode"], "manual_handoff")
        with self.assertRaises(ValueError):
            routing.resume(cp | dict(payload="{}"), dict(id="b"))
        with self.assertRaises(ValueError):
            routing.checkpoint({})
        for secret in (
            "gho_1234567890abcdef",
            "Bearer abcdefghijklmnop",
            "AIzaSyDummyKey1234567890",
            "JARVIS_WORKER_TOKEN=abc123",
        ):
            with self.assertRaises(ValueError):
                routing.checkpoint(_sample_state(evidence=secret))

    def test_profiles_from_workers_fail_closed(self):
        now = 1000.0
        w_ok = {
            "worker_id": "lenovo-1",
            "status": "idle",
            "last_heartbeat_ts": now - 5,
            "executors": ["ollama", "repo_readonly", "system_info"],
            "capabilities": {
                "zero_extra_cost": True,
                "ollama_models": ["qwen2.5:1.5b"],
                "stateless_executors": ["ollama", "repo_readonly", "system_info"],
            },
        }
        profs = routing.profiles_from_workers({"workers": [w_ok]}, now_ts=now)
        ollama = next(p for p in profs if p["id"] == "ollama")
        self.assertTrue(ollama["available"])
        self.assertTrue(ollama["fresh_session"])
        # Without stateless_executors declaration, fresh_session MUST be False.
        w_no_decl = dict(w_ok, capabilities={"zero_extra_cost": True})
        profs_nd = routing.profiles_from_workers({"workers": [w_no_decl]}, now_ts=now)
        self.assertFalse(next(p for p in profs_nd if p["id"] == "ollama")["fresh_session"])
        # Busy, stale, memory_guard_active, or missing zero_extra_cost must be excluded.
        for bad in (
            dict(status="running:T1"),
            dict(last_heartbeat_ts=now - 200),
            dict(last_heartbeat_ts=now - 200, online=True),
            dict(last_heartbeat_ts=None, online=True),
            dict(last_heartbeat_ts=now + 100, online=True),
            dict(capabilities={"zero_extra_cost": True, "memory_guard_active": True}),
            dict(capabilities={}),
        ):
            bad_profs = routing.profiles_from_workers({"workers": [w_ok | bad]}, now_ts=now)
            self.assertFalse(next(p for p in bad_profs if p["id"] == "ollama")["available"])


class _FakeOllamaExecutor:
    def __init__(self, outputs):
        self._outputs = list(outputs)
        self.seen_tasks = []

    def get_executors(self):
        executors = ["auto", "system_info", "repo_readonly", "mission_ops", "ollama"]
        caps = {
            "host": "TEST-LENOVO",
            "os": "TestOS",
            "python": "3.12",
            "outbound_only": True,
            "listening_ports": 0,
            "zero_extra_cost": True,
            "ollama_models": ["qwen2.5:1.5b"],
            "stateless_executors": ["system_info", "repo_readonly", "mission_ops", "ollama"],
        }
        return executors, caps

    def execute(self, task):
        self.seen_tasks.append(dict(task))
        out = self._outputs.pop(0) if self._outputs else "UNEXPECTED"
        return {
            "status": "completed",
            "executor_used": "ollama:qwen2.5:1.5b",
            "exit_code": 0,
            "output": out,
            "stderr": "",
            "error": None,
            "metadata": {
                "model": "qwen2.5:1.5b",
                "prompt_eval_count": 20,
                "eval_count": 6,
                "total_tokens": 26,
                "fresh_session": True,
            },
            "result_sha256": jarvis_local_worker._sha256_result(task["task_id"], "completed", out),
        }


class _FakeResp:
    def __init__(self, status, headers, body_dict):
        self.status = status
        self.headers = headers
        self._raw = json.dumps(body_dict).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class TestGcsMultiInstance(unittest.TestCase):
    """Two independent gateways share a generation-fenced, in-memory GCS double."""

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.clock = [1000.]
        self.backend = jarvis_mcp._default_relay_state()
        self.gen = 1
        self.writes = 0
        self.reads = 0
        self.lock = threading.RLock()
        self.env = {
            "JARVIS_ACCESS_TOKEN": "test-only",
            "JARVIS_MCP_TOKEN": "test-only",
            "JARVIS_WORKER_TOKEN": "test-only",
            "JARVIS_SIGNING_SECRET": "test-signing-secret-not-production",
        }
        self.a = self._gateway("a")
        self.b = self._gateway("b")
        self.w = {"worker_id": "slot-a", "host": "test", "executors": ["system_info"],
                  "capabilities": {"zero_extra_cost": True}}

    def _read(self):
        with self.lock:
            self.reads += 1
            return json.loads(json.dumps(self.backend)), self.gen

    def _write(self, state, gen):
        with self.lock:
            if gen != self.gen:
                raise HTTPError("https://example.test", 412, "stale generation", {}, None)
            self.backend = json.loads(json.dumps(state))
            self.gen += 1
            self.writes += 1
            return self.gen

    def _gateway(self, name):
        app = jarvis_server.JarvisApp(env=self.env,
                state_file=self.root / f"{name}-state.json",
                memory_file=self.root / f"{name}-memory.json",
                relay_file=self.root / f"{name}-relay.json", mcp_clock=lambda: self.clock[0])
        gw = app.mcp_gateway
        gw.relay.bucket = "mock-only"
        gw.relay._gcs_read = self._read
        gw.relay._gcs_write = self._write
        return gw

    def _enqueue(self, gateway, key):
        reply = gateway._call_tool("jarvis_dispatch_task", {
            "agent": "system_info", "prompt": "diagnostic", "wait_seconds": 0, "dedup_key": key})
        return reply["structuredContent"]["task"]["task_id"]

    def test_frequent_ram_heartbeats_do_not_hide_remote_queue_forever(self):
        self.assertIsNone(self.a.handle_worker_poll(self.w)[1]["task"])
        self.clock[0] += 1
        task_id = self._enqueue(self.b, "remote")
        writes_before = self.writes
        for offset in range(15, 120, 15):
            self.clock[0] = 1000. + offset
            self.assertIsNone(self.a.handle_worker_poll(self.w)[1]["task"])
        self.assertEqual(self.writes, writes_before)
        self.clock[0] = 1121.
        claimed = self.a.handle_worker_poll(self.w)[1]["task"]
        self.assertIsNotNone(claimed)
        self.assertEqual(claimed["task_id"], task_id)
        self.assertEqual(self.backend["tasks"][task_id]["lease_id"], claimed["lease_id"])

    def test_cache_preview_race_must_commit_claim_before_returning(self):
        self.a.handle_worker_poll(self.w)
        self.clock[0] += 1
        original_mutate = self.a.relay.mutate
        added = []
        def interleave(fn, *, persist=True):
            if not persist and not added:
                added.append(self._enqueue(self.b, "interleaved"))
                self.a.relay.read(max_age=0.)
            return original_mutate(fn, persist=persist)
        self.a.relay.mutate = interleave
        claim = self.a.handle_worker_poll(self.w)[1]["task"]
        self.assertIsNotNone(claim)
        self.assertEqual(claim["task_id"], added[0])
        durable = self.backend["tasks"][added[0]]
        self.assertEqual(durable["status"], "running")
        self.assertEqual(durable["lease_id"], claim["lease_id"])
        w2 = self.w | {"worker_id": "slot-b"}
        self.assertIsNone(self.b.handle_worker_poll(w2)[1]["task"])

    def test_failed_cas_never_publishes_speculative_claim(self):
        tid = self._enqueue(self.b, "cas-failure")
        self.a.relay.read(max_age=0.)
        def fail(_state, _gen):
            raise HTTPError("https://example.test", 412, "forced conflict", {}, None)
        self.a.relay._gcs_write = fail
        with self.assertRaises(HTTPError):
            self.a.handle_worker_poll(self.w)
        self.assertEqual(self.backend["tasks"][tid]["status"], "queued")
        self.assertEqual(self.a.relay.read(max_age=120.)["tasks"][tid]["status"], "queued")
        self.assertNotIn("slot-a", self.a.relay._live_heartbeats)

    def test_two_instances_compete_for_one_task_and_one_wins(self):
        tid = self._enqueue(self.b, "concurrent")
        barrier = threading.Barrier(2)
        for gw in (self.a, self.b):
            def first_write_only(write):
                first = [True]
                def synchronized(state, gen):
                    if first[0]:
                        first[0] = False
                        barrier.wait(timeout=3.)
                    return write(state, gen)
                return synchronized
            gw.relay._gcs_write = first_write_only(gw.relay._gcs_write)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            a = pool.submit(self.a.handle_worker_poll, self.w)
            b = pool.submit(self.b.handle_worker_poll, self.w | {"worker_id": "slot-b"})
            responses = [a.result(timeout=5.)[1]["task"], b.result(timeout=5.)[1]["task"]]
        claims = [t for t in responses if t]
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0]["task_id"], tid)
        self.assertEqual(self.backend["tasks"][tid]["lease_id"], claims[0]["lease_id"])
        self.assertEqual(self.backend["tasks"][tid]["attempt"], 1)

    def test_running_heartbeat_extends_lease_durably(self):
        tid = self._enqueue(self.b, "renew")
        claim = self.a.handle_worker_poll(self.w)[1]["task"]
        self.assertEqual(claim["task_id"], tid)
        hb = self.w | {"status": f"running:{tid}"}
        writes_before = self.writes
        self.clock[0] += 5.
        self.assertEqual(self.a.handle_worker_heartbeat(hb)[0], 200)
        self.assertEqual(self.writes, writes_before)
        self.clock[0] += 60.
        self.assertEqual(self.a.handle_worker_heartbeat(hb)[0], 200)
        renewed = self.backend["tasks"][tid]["leased_until_ts"]
        self.assertGreater(renewed, claim["leased_until_ts"])
        self.clock[0] = claim["leased_until_ts"] + 1.
        self.assertIsNone(self.b.handle_worker_poll(self.w | {"worker_id": "slot-b"})[1]["task"])
        self.assertEqual(self.backend["tasks"][tid]["lease_id"], claim["lease_id"])
        self.assertEqual(self.backend["tasks"][tid]["requeue_count"], 0)

    def test_signed_relay_receipt_bypasses_stale_cache_without_extra_polling(self):
        self.a.handle_worker_poll(self.w)
        self.clock[0] += 1.
        tid = self._enqueue(self.b, "hinted")
        secret = self.a.app.signing_secret
        token = jarvis_mcp._sign_payload(secret, "relay_refresh", {
            "worker_id": self.w["worker_id"], "successor": tid, "exp": time.time() + 29.})
        foreign = jarvis_mcp._sign_payload(secret, "relay_refresh", {
            "worker_id": "other", "successor": tid, "exp": time.time() + 29.})
        for invalid in ("forged", foreign):
            self.assertIsNone(self.a.handle_worker_poll(self.w | {"relay_refresh_receipt": invalid})[1]["task"])
        claimed = self.a.handle_worker_poll(self.w | {"relay_refresh_receipt": token})[1]["task"]
        self.assertEqual(claimed["task_id"], tid)
        self.assertEqual(self.backend["tasks"][tid]["lease_id"], claimed["lease_id"])
        self.assertFalse(self.a._consume_relay_refresh_receipt(self.w["worker_id"], token))
        self.assertEqual(self.a.handle_worker_result({"worker_id": self.w["worker_id"],
            "task_id": tid, "lease_id": claimed["lease_id"], "status": "completed", "exit_code": 0, "output": "ok"})[0], 200)
        reads_before = self.reads
        self.assertIsNone(self.a.handle_worker_poll(self.w | {"relay_refresh_receipt": token})[1]["task"])
        self.assertEqual(self.reads, reads_before)


class TestRelayHandlerIntegration(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)
        self.clock_now = [1000.0]
        self.env = {
            "JARVIS_ACCESS_TOKEN": "test-access",
            "JARVIS_MCP_TOKEN": "test-mcp",
            "JARVIS_WORKER_TOKEN": "test-worker",
            "JARVIS_SIGNING_SECRET": "test-signing-secret-1234567890",
            "JARVIS_PUBLIC_URL": "http://127.0.0.1",
        }
        self.opener = build_opener(ProxyHandler({}))
        self.app, self.server, self.srv_thread, self.base = self._start_server()

    def _start_server(self):
        app = jarvis_server.JarvisApp(
            env=self.env,
            state_file=self.tmp_path / "state.json",
            memory_file=self.tmp_path / "memory.json",
            relay_file=self.tmp_path / "relay.json",
            mcp_clock=lambda: self.clock_now[0],
        )
        server = ThreadingHTTPServer(("127.0.0.1", 0), jarvis_server.make_handler(app))
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return app, server, thread, f"http://127.0.0.1:{server.server_port}"

    def _stop_server(self, server, thread):
        try:
            server.shutdown()
        finally:
            server.server_close()
        thread.join(timeout=3.0)

    def tearDown(self):
        if self.server is not None:
            self._stop_server(self.server, self.srv_thread)
            self.server = None

    def _post(self, path, body, token, base=None):
        req = Request(
            (base or self.base) + path,
            data=json.dumps(body).encode("utf-8"),
            method="POST",
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        )
        try:
            with self.opener.open(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _make_worker(self, executor, worker_id="w-pilot-1", base=None):
        return jarvis_local_worker.OutboundWorkerClient(
            base or self.base,
            self.env["JARVIS_WORKER_TOKEN"],
            worker_id=worker_id,
            executor=executor,
            idle_interval=0.2,
            burst_interval=0.1,
        )

    def test_end_to_end_single_seed_chains_two_tasks(self):
        fake = _FakeOllamaExecutor(["COIPO_RELAY_OK", "COIPO_RELAY_DONE"])
        worker = self._make_worker(fake)
        worker.send_heartbeat("idle")
        parent_id, _ = self.app.mcp_gateway.seed_isolated_relay_pilot(authorized=True)

        step1 = worker.run_once()
        child_id = step1["ack"]["successor_task_id"]
        self.assertIsNotNone(child_id)
        self.assertEqual(step1["ack"]["successor_session_mode"], "fresh_session")
        self.assertTrue(step1["ack"]["successor_checkpoint_sha256"])
        receipt = step1["ack"]["relay_refresh_receipt"]
        self.assertEqual(worker._next_relay_receipt, receipt)

        posts = []
        original_post = worker._post_json
        def capture(path, body, *args, **kwargs):
            if path == "/api/worker/poll":
                posts.append(body)
            return original_post(path, body, *args, **kwargs)
        worker._post_json = capture
        step2 = worker.run_once()
        self.assertEqual(step2["task_id"], child_id)
        self.assertIsNone(step2["ack"]["successor_task_id"])
        self.assertEqual(posts[0]["relay_refresh_receipt"], receipt)
        self.assertIsNone(worker._next_relay_receipt)

        state = self.app.mcp_gateway.relay.read(max_age=0.0)
        self.assertEqual(len(state["tasks"]), 2)
        child = state["tasks"][child_id]
        self.assertEqual(child["parent_task_id"], parent_id)
        self.assertEqual(child["status"], "completed")
        self.assertEqual(child["output"], "COIPO_RELAY_DONE")
        self.assertEqual(child["session_mode"], "fresh_session")
        self.assertEqual(child["allowed_tools"], [])
        cp_state = routing.verify_checkpoint(child["context_checkpoint"])
        self.assertIn(parent_id, cp_state["evidence"])
        self.assertIn(state["tasks"][parent_id]["result_sha256"], cp_state["evidence"])

    def test_duplicate_expired_missing_lease_queued_and_failed_rejected(self):
        fake = _FakeOllamaExecutor(["COIPO_RELAY_OK"])
        worker = self._make_worker(fake)
        worker.send_heartbeat("idle")
        parent_id, _ = self.app.mcp_gateway.seed_isolated_relay_pilot(authorized=True)

        # Completing while still queued must fail closed.
        st_q, body_q = self._post(
            "/api/worker/result",
            {"worker_id": "w-pilot-1", "task_id": parent_id, "lease_id": "fake", "status": "completed", "exit_code": 0, "output": "COIPO_RELAY_OK"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_q, 409)
        self.assertEqual(body_q["error"], "invalid_relay_lease")

        # Claim task
        _, poll = self._post(
            "/api/worker/poll",
            {"worker_id": "w-pilot-1", "host": "H", "executors": ["ollama"], "capabilities": {"zero_extra_cost": True, "ollama_models": ["qwen2.5:1.5b"]}},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        lease_id = poll["task"]["lease_id"]

        # Missing lease rejected
        st_m, body_m = self._post(
            "/api/worker/result",
            {"worker_id": "w-pilot-1", "task_id": parent_id, "lease_id": "", "status": "completed", "exit_code": 0, "output": "COIPO_RELAY_OK"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_m, 409)
        self.assertEqual(body_m["error"], "invalid_relay_lease")

        # Worker mismatch rejected
        st_w, body_w = self._post(
            "/api/worker/result",
            {"worker_id": "w-other", "task_id": parent_id, "lease_id": lease_id, "status": "completed", "exit_code": 0, "output": "COIPO_RELAY_OK"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_w, 409)
        self.assertEqual(body_w["error"], "worker_mismatch")

        # Expired lease rejected
        self.clock_now[0] = float(poll["task"]["leased_until_ts"]) + 5.0
        st_e, body_e = self._post(
            "/api/worker/result",
            {"worker_id": "w-pilot-1", "task_id": parent_id, "lease_id": lease_id, "status": "completed", "exit_code": 0, "output": "COIPO_RELAY_OK"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_e, 409)
        self.assertEqual(body_e["error"], "invalid_relay_lease")

        # Bring clock back and report failed result -> completes without successor.
        self.clock_now[0] = float(poll["task"]["leased_until_ts"]) - 5.0
        st_f, body_f = self._post(
            "/api/worker/result",
            {"worker_id": "w-pilot-1", "task_id": parent_id, "lease_id": lease_id, "status": "failed", "exit_code": 1, "output": "ERR"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_f, 200)
        self.assertIsNone(body_f["successor_task_id"])

        # Duplicate report rejected
        st_dup, body_dup = self._post(
            "/api/worker/result",
            {"worker_id": "w-pilot-1", "task_id": parent_id, "lease_id": lease_id, "status": "completed", "exit_code": 0, "output": "COIPO_RELAY_OK"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_dup, 409)
        self.assertEqual(body_dup["error"], "task_already_finished")
        self.assertEqual(len(self.app.mcp_gateway.relay.read(max_age=0.0)["tasks"]), 1)

    def test_restart_persistence_and_concurrent_completion(self):
        fake = _FakeOllamaExecutor(["COIPO_RELAY_OK", "COIPO_RELAY_DONE"])
        worker = self._make_worker(fake)
        worker.send_heartbeat("idle")
        parent_id, _ = self.app.mcp_gateway.seed_isolated_relay_pilot(authorized=True)

        _, poll = self._post(
            "/api/worker/poll",
            {"worker_id": "w-pilot-1", "host": "H", "executors": ["ollama"], "capabilities": {"zero_extra_cost": True, "ollama_models": ["qwen2.5:1.5b"], "stateless_executors": ["ollama"]}},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        lease_id = poll["task"]["lease_id"]

        # Two concurrent completion requests -> exactly one 200 and one 409.
        payload = {"worker_id": "w-pilot-1", "task_id": parent_id, "lease_id": lease_id, "status": "completed", "exit_code": 0, "output": "COIPO_RELAY_OK"}
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda _: self._post("/api/worker/result", payload, self.env["JARVIS_WORKER_TOKEN"]), range(2)))
        codes = sorted(code for code, _ in results)
        self.assertEqual(codes, [200, 409])
        child_id = next(body["successor_task_id"] for code, body in results if code == 200)

        # Restart server on the exact same relay.json
        self._stop_server(self.server, self.srv_thread)
        self.app, self.server, self.srv_thread, self.base = self._start_server()
        worker.cloud_url = self.base
        step2 = worker.run_once()
        self.assertEqual(step2["task_id"], child_id)
        self.assertEqual(step2["outcome"]["output"], "COIPO_RELAY_OK")  # first unused fake output
        state = self.app.mcp_gateway.relay.read(max_age=0.0)
        self.assertEqual(len(state["tasks"]), 2)
        self.assertEqual(state["tasks"][child_id]["status"], "completed")

    def test_gcs_cas_412_retry_and_seed_blocked_on_gcs(self):
        gcs_env = dict(self.env, JARVIS_RELAY_BUCKET="prod-bucket-mock")
        gcs_app = jarvis_server.JarvisApp(
            env=gcs_env,
            state_file=self.tmp_path / "gs_state.json",
            memory_file=self.tmp_path / "gs_mem.json",
        )
        with self.assertRaises(ValueError):
            gcs_app.mcp_gateway.seed_isolated_relay_pilot(authorized=True)

        # Verify RelayStore CAS retries HTTP 412 cleanly.
        stored = {
            "state": {
                "workers": {},
                "tasks": {},
                "oauth_clients": {},
                "used_codes": {},
                "telegram_updates": {},
                "requeue_total": 0,
            },
            "gen": 1,
            "writes": 0,
        }

        class _MockOpener:
            def open(self, req, timeout=10):
                url = req.full_url
                if "metadata.google.internal" in url:
                    return _FakeResp(200, {}, {"access_token": "tok", "expires_in": 300})
                if req.get_method() == "GET":
                    return _FakeResp(200, {"x-goog-generation": str(stored["gen"])}, stored["state"])
                stored["writes"] += 1
                if stored["writes"] == 1:
                    raise HTTPError(url, 412, "Precondition Failed", {}, io.BytesIO(b""))
                stored["state"] = json.loads(req.data.decode("utf-8"))
                stored["gen"] += 1
                return _FakeResp(200, {}, {"generation": str(stored["gen"])})

        store = jarvis_mcp.RelayStore(env={"JARVIS_RELAY_BUCKET": "b"}, opener=_MockOpener())
        def mut(st, now):
            seed_pilot(st, now, authorized=True, local_executor_verified=True)
            return "ok", True
        self.assertEqual(store.mutate(mut, persist=True), "ok")
        self.assertEqual(stored["writes"], 2)
        self.assertIn("RELAY-PILOT-001", stored["state"]["tasks"])

    def test_mcp_route_context_tool_and_relay_switch_off(self):
        fake = _FakeOllamaExecutor(["COIPO_RELAY_OK"])
        worker = self._make_worker(fake)
        worker.send_heartbeat("idle")

        st, resp = self._post(
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "jarvis_route_context",
                    "arguments": {
                        "task_class": "repo_inspect",
                        "authorized_tools": ["repo_read"],
                        "used_tokens": 700,
                        "limit_tokens": 1000,
                        "checkpoint_state": _sample_state(),
                    },
                },
            },
            self.env["JARVIS_MCP_TOKEN"],
        )
        self.assertEqual(st, 200)
        sc = resp["result"]["structuredContent"]
        self.assertTrue(sc["ok"])
        self.assertEqual(sc["selected"]["provider"], "repo_readonly")
        self.assertEqual(sc["selected"]["tools"], ["repo_read"])
        self.assertTrue(sc["rollover_recommended"])
        self.assertEqual(sc["handoff"]["mode"], "fresh_session")

        # Fail-closed relay successor when ollama is switched OFF and no other analysis provider exists.
        state = {
            "workers": {
                "w1": {
                    "worker_id": "w1",
                    "status": "idle",
                    "last_heartbeat_ts": 1000.0,
                    "executors": ["ollama"],
                    "capabilities": {"zero_extra_cost": True, "ollama_models": ["qwen2.5:1.5b"]},
                }
            },
            "tasks": {},
        }
        tid = seed_pilot(state, 1000.0, authorized=True, local_executor_verified=True, provider_switches={"ollama": "OFF"}, require_live_provider=True)
        p = state["tasks"][tid]
        p.update(status="completed", exit_code=0, output="COIPO_RELAY_OK")
        self.assertIsNone(enqueue_successor(state, p, 1001.0))
        self.assertEqual(p.get("relay_blocked_reason"), "no_eligible_provider")

    def test_seed_and_claim_revalidate_provider(self):
        fake = _FakeOllamaExecutor(["COIPO_RELAY_OK"])
        worker = self._make_worker(fake)
        worker.send_heartbeat("idle")
        gateway = self.app.mcp_gateway
        with self.assertRaises(ValueError):
            gateway.seed_isolated_relay_pilot(authorized=True, require_live_provider=False)
        with self.assertRaises(RuntimeError):
            gateway.seed_isolated_relay_pilot(authorized=True, provider_switches={"ollama": "OFF"})
        parent_id, _ = gateway.seed_isolated_relay_pilot(authorized=True)
        # Worker loses its verified zero-cost status after seeding but before claiming.
        _, poll = self._post("/api/worker/poll",
            {"worker_id": "w-pilot-1", "host": "H", "executors": ["ollama"], "capabilities": {}},
            self.env["JARVIS_WORKER_TOKEN"])
        self.assertIsNone(poll["task"])
        worker.send_heartbeat("idle")
        step = worker.run_once()
        self.assertEqual(step["task_id"], parent_id)
        self.assertIsNotNone(step["ack"]["successor_task_id"])

    def test_child_result_fencing_sprint22_audit(self):
        fake = _FakeOllamaExecutor(["COIPO_RELAY_OK", "COIPO_RELAY_DONE"])
        worker = self._make_worker(fake)
        worker.send_heartbeat("idle")
        self.app.mcp_gateway.seed_isolated_relay_pilot(authorized=True)
        step1 = worker.run_once()
        child_id = step1["ack"]["successor_task_id"]

        # Child still queued -> rejected 409 invalid_relay_lease
        st_q, body_q = self._post(
            "/api/worker/result",
            {"worker_id": "w-pilot-1", "task_id": child_id, "lease_id": "fake", "status": "completed", "exit_code": 0, "output": "X"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_q, 409)
        self.assertEqual(body_q["error"], "invalid_relay_lease")

        # Claim child
        _, poll = self._post(
            "/api/worker/poll",
            {"worker_id": "w-pilot-1", "host": "H", "executors": ["ollama"], "capabilities": {"zero_extra_cost": True, "ollama_models": ["qwen2.5:1.5b"], "stateless_executors": ["ollama"]}},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(poll["task"]["task_id"], child_id)
        lease_id = poll["task"]["lease_id"]

        # Empty lease rejected
        st_m, body_m = self._post(
            "/api/worker/result",
            {"worker_id": "w-pilot-1", "task_id": child_id, "lease_id": "", "status": "completed", "exit_code": 0, "output": "X"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_m, 409)
        self.assertEqual(body_m["error"], "invalid_relay_lease")

        # Worker mismatch rejected
        st_w, body_w = self._post(
            "/api/worker/result",
            {"worker_id": "w-other", "task_id": child_id, "lease_id": lease_id, "status": "completed", "exit_code": 0, "output": "X"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_w, 409)
        self.assertEqual(body_w["error"], "worker_mismatch")

        # Expired lease rejected
        self.clock_now[0] = float(poll["task"]["leased_until_ts"]) + 10.0
        st_e, body_e = self._post(
            "/api/worker/result",
            {"worker_id": "w-pilot-1", "task_id": child_id, "lease_id": lease_id, "status": "completed", "exit_code": 0, "output": "X"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_e, 409)
        self.assertEqual(body_e["error"], "invalid_relay_lease")

        # Valid finish accepted, duplicate rejected
        self.clock_now[0] = float(poll["task"]["leased_until_ts"]) - 10.0
        st_ok, _ = self._post(
            "/api/worker/result",
            {"worker_id": "w-pilot-1", "task_id": child_id, "lease_id": lease_id, "status": "completed", "exit_code": 0, "output": "COIPO_RELAY_DONE"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_ok, 200)
        st_dup, body_dup = self._post(
            "/api/worker/result",
            {"worker_id": "w-pilot-1", "task_id": child_id, "lease_id": lease_id, "status": "completed", "exit_code": 0, "output": "COIPO_RELAY_DONE"},
            self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(st_dup, 409)
        self.assertEqual(body_dup["error"], "task_already_finished")

    def test_quota_fallback_parse_agy_and_compact_prompt(self):
        raw_usage = (
            "Gemini Models\tWeekly Limit Remaining\t97%\t2026-12-26T16:47:40Z\n"
            "Gemini Models\tFive Hour Limit Remaining\t89%\t2026-12-19T22:10:29Z\n"
            "Claude and GPT models\tWeekly Limit Remaining\t15%\t2026-12-20T01:17:09Z\n"
            "Claude and GPT models\tFive Hour Limit Remaining\t87%\t2026-12-19T22:47:06Z\n"
        )
        parsed = routing.parse_agy_usage(raw_usage)
        self.assertEqual(parsed["gemini"], {"weekly_pct": 97, "five_hour_pct": 89})
        self.assertEqual(parsed["claude"], {"weekly_pct": 15, "five_hour_pct": 87})
        self.assertEqual(routing.parse_agy_usage(""), {})

        low_q = dict(id="a", available=True, zero_extra_cost=True, capabilities=[], quota_remaining_pct=5)
        exh = dict(id="b", available=True, zero_extra_cost=True, capabilities=[], quota_exhausted=True)
        ok_p = dict(id="c", available=True, zero_extra_cost=True, capabilities=[], quota_remaining_pct=50, skills=["lean"])
        self.assertEqual(routing.select("analysis", [low_q, exh, ok_p], [])["provider"], "c")
        self.assertIsNone(routing.select("analysis", [ok_p], [], required_skills=["missing"]))
        self.assertEqual(routing.select("analysis", [ok_p], [], required_skills=["lean"])["provider"], "c")

        cp = routing.checkpoint(_sample_state(decisions="long " * 80, pending="more " * 80))
        compact = routing.compact_checkpoint_prompt(cp, "Reply OK")
        self.assertGreater(compact["chars_saved"], 0)
        self.assertIn(cp["sha256"][:12], compact["prompt"])

    def test_executor_tool_scoping_and_dispatch_checkpoint_validation(self):
        exec_obj = jarvis_local_worker.LocalTaskExecutor(repo_root=Path(__file__).resolve().parents[1])
        denied = exec_obj.execute({"task_id": "T-SCOPE", "agent": "repo_readonly", "prompt": "git_status", "allowed_tools": []})
        self.assertEqual(denied["status"], "failed")
        self.assertIn("tool_not_authorized_for_task", denied["error"])

        cp = routing.checkpoint(_sample_state())
        st_ok, resp_ok = self._post(
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {
                    "name": "jarvis_dispatch_task",
                    "arguments": {
                        "agent": "repo_readonly",
                        "prompt": "git_status",
                        "wait_seconds": 0,
                        "allowed_tools": ["repo_read"],
                        "context_checkpoint": cp,
                    },
                },
            },
            self.env["JARVIS_MCP_TOKEN"],
        )
        self.assertEqual(st_ok, 200)
        t = resp_ok["result"]["structuredContent"]["task"]
        self.assertEqual(t["allowed_tools"], ["repo_read"])
        self.assertEqual(t["context_checkpoint"]["sha256"], cp["sha256"])

        bad_cp = dict(cp, payload="{}")
        st_bad, resp_bad = self._post(
            "/mcp",
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "jarvis_dispatch_task",
                    "arguments": {"agent": "ollama", "prompt": "hi", "wait_seconds": 0, "context_checkpoint": bad_cp},
                },
            },
            self.env["JARVIS_MCP_TOKEN"],
        )
        self.assertEqual(st_bad, 200)
        self.assertTrue(resp_bad["result"]["isError"])

    def test_cross_provider_autonomous_two_step_chain(self):
        class _CrossFakeExec(_FakeOllamaExecutor):
            def execute(self, task):
                if task.get("agent") == "repo_readonly":
                    out = "## jarvis2-relay-pilot"
                    return {
                        "status": "completed",
                        "executor_used": "repo_readonly",
                        "exit_code": 0,
                        "output": out,
                        "stderr": "",
                        "error": None,
                        "metadata": {"allowed_tools": list(task.get("allowed_tools") or [])},
                        "result_sha256": jarvis_local_worker._sha256_result(task["task_id"], "completed", out),
                    }
                return super().execute(task)

        fake = _CrossFakeExec(["COIPO_CROSS_PROVIDER_OK"])
        worker = self._make_worker(fake)
        worker.send_heartbeat("idle")
        parent_id, _ = self.app.mcp_gateway.seed_isolated_relay_pilot(authorized=True, mode="cross_provider")
        step1 = worker.run_once()
        self.assertEqual(step1["task_id"], parent_id)
        child_id = step1["ack"]["successor_task_id"]
        self.assertIsNotNone(child_id)
        step2 = worker.run_once()
        self.assertEqual(step2["task_id"], child_id)
        self.assertEqual(step2["outcome"]["output"], "COIPO_CROSS_PROVIDER_OK")
        state = self.app.mcp_gateway.relay.read(max_age=0.0)
        self.assertEqual(len(state["tasks"]), 2)
        self.assertEqual(state["tasks"][parent_id]["executor_used"], "repo_readonly")
        self.assertTrue(state["tasks"][child_id]["executor_used"].startswith("ollama:"))
        self.assertGreater(state["tasks"][child_id]["compact_prompt_metrics"]["chars_saved"], 0)


if __name__ == "__main__":
    unittest.main()
