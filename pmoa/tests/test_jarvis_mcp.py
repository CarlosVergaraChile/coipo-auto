import base64
import hashlib
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlparse
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener, urlopen

from pmoa import jarvis_server


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class JarvisMcpGatewayTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)
        self.env = {
            "JARVIS_ACCESS_TOKEN": "master-passcode-test",
            "JARVIS_MCP_TOKEN": "dedicated-mcp-token-test",
            "JARVIS_WORKER_TOKEN": "dedicated-worker-token-test",
            "JARVIS_SIGNING_SECRET": "signing-secret-test-1234567890",
            "JARVIS_PUBLIC_URL": "https://jarvis.example.test",
        }
        self.app = jarvis_server.JarvisApp(
            env=self.env,
            state_file=self.tmp_path / "state.json",
            memory_file=self.tmp_path / "memory.json",
            relay_file=self.tmp_path / "relay.json",
        )
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), jarvis_server.make_handler(self.app))
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.no_redirect = build_opener(_NoRedirect(), ProxyHandler({}))

    def _req(self, method, path, *, json_body=None, form_body=None, token=None, headers=None):
        hdrs = dict(headers or {})
        data = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/json")
        elif form_body is not None:
            data = urlencode(form_body).encode("utf-8")
            hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
        if token is not None:
            hdrs["Authorization"] = f"Bearer {token}"
        req = Request(self.base + path, data=data, headers=hdrs, method=method)
        try:
            with self.no_redirect.open(req, timeout=5) as resp:
                return resp.status, dict(resp.headers), resp.read().decode("utf-8")
        except HTTPError as exc:
            return exc.code, dict(exc.headers), exc.read().decode("utf-8")

    def test_auth_separation_and_www_authenticate(self):
        status, hdrs, _ = self._req("POST", "/mcp", json_body={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(status, 401)
        self.assertIn(
            'resource_metadata="https://jarvis.example.test/.well-known/oauth-protected-resource"',
            hdrs.get("WWW-Authenticate", ""),
        )

        # Worker token must NOT work on /mcp
        status, _, _ = self._req(
            "POST",
            "/mcp",
            json_body={"jsonrpc": "2.0", "id": 1, "method": "initialize"},
            token=self.env["JARVIS_WORKER_TOKEN"],
        )
        self.assertEqual(status, 401)

        # MCP token must NOT work on /api/worker/*
        status, _, _ = self._req(
            "POST",
            "/api/worker/heartbeat",
            json_body={"worker_id": "w1"},
            token=self.env["JARVIS_MCP_TOKEN"],
        )
        self.assertEqual(status, 401)

        # GET /mcp returns 405
        status, hdrs, _ = self._req("GET", "/mcp")
        self.assertEqual(status, 405)
        self.assertIn("POST", hdrs.get("Allow", ""))

    def test_oauth_dcr_pkce_flow_and_replay_protection(self):
        st, _, prm_raw = self._req("GET", "/.well-known/oauth-protected-resource")
        self.assertEqual(st, 200)
        prm = json.loads(prm_raw)
        self.assertEqual(prm["resource"], "https://jarvis.example.test/mcp")

        st, _, asm_raw = self._req("GET", "/.well-known/oauth-authorization-server")
        self.assertEqual(st, 200)
        asm = json.loads(asm_raw)
        self.assertIn("S256", asm["code_challenge_methods_supported"])

        # DCR registration
        st, _, reg_raw = self._req(
            "POST",
            "/oauth/register",
            json_body={
                "client_name": "ChatGPT Test",
                "redirect_uris": ["https://chatgpt.com/connector_platform_oauth_redirect"],
            },
        )
        self.assertEqual(st, 201)
        client = json.loads(reg_raw)
        client_id = client["client_id"]
        redirect_uri = client["redirect_uris"][0]

        verifier = "test_pkce_verifier_" + ("a" * 32)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")

        # GET authorize screen
        q = urlencode({
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "xyz123",
            "scope": "mcp:tools mcp:tasks",
        })
        st, _, html_body = self._req("GET", f"/oauth/authorize?{q}")
        self.assertEqual(st, 200)
        m = re.search(r"name='csrf_token' value='([^']+)'", html_body)
        self.assertIsNotNone(m)
        csrf_token = m.group(1)

        # Wrong passcode returns 401
        st, _, _ = self._req(
            "POST",
            "/oauth/authorize",
            form_body={
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "xyz123",
                "scope": "mcp:tools mcp:tasks",
                "csrf_token": csrf_token,
                "passcode": "wrong-pass",
            },
        )
        self.assertEqual(st, 401)

        # Correct passcode redirects with authorization code
        st, hdrs, _ = self._req(
            "POST",
            "/oauth/authorize",
            form_body={
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "state": "xyz123",
                "scope": "mcp:tools mcp:tasks",
                "csrf_token": csrf_token,
                "passcode": self.env["JARVIS_ACCESS_TOKEN"],
            },
        )
        self.assertEqual(st, 302)
        loc = hdrs["Location"]
        q_back = dict(parse_qsl(urlparse(loc).query))
        self.assertEqual(q_back["state"], "xyz123")
        auth_code = q_back["code"]

        # Wrong PKCE verifier rejected
        st, _, err_raw = self._req(
            "POST",
            "/oauth/token",
            form_body={
                "grant_type": "authorization_code",
                "code": auth_code,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "code_verifier": "wrong_verifier_" + ("b" * 35),
            },
        )
        self.assertEqual(st, 400)
        self.assertEqual(json.loads(err_raw)["error"], "invalid_grant")

        # Valid token exchange
        st, _, tok_raw = self._req(
            "POST",
            "/oauth/token",
            form_body={
                "grant_type": "authorization_code",
                "code": auth_code,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "code_verifier": verifier,
            },
        )
        self.assertEqual(st, 200)
        tok = json.loads(tok_raw)
        self.assertEqual(tok["token_type"], "Bearer")
        self.assertTrue(tok["access_token"].startswith("mcp_at."))

        # Replay of authorization_code rejected
        st, _, _ = self._req(
            "POST",
            "/oauth/token",
            form_body={
                "grant_type": "authorization_code",
                "code": auth_code,
                "redirect_uri": redirect_uri,
                "client_id": client_id,
                "code_verifier": verifier,
            },
        )
        self.assertEqual(st, 400)

        # Access token works on /mcp
        st, hdrs, init_raw = self._req(
            "POST",
            "/mcp",
            token=tok["access_token"],
            json_body={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "chatgpt"}},
            },
        )
        self.assertEqual(st, 200)
        self.assertTrue(hdrs.get("Mcp-Session-Id"))
        init_res = json.loads(init_raw)["result"]
        self.assertEqual(init_res["protocolVersion"], "2025-06-18")

        # Refresh token rotates tokens
        st, _, ref_raw = self._req(
            "POST",
            "/oauth/token",
            form_body={"grant_type": "refresh_token", "refresh_token": tok["refresh_token"], "client_id": client_id},
        )
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(ref_raw)["access_token"].startswith("mcp_at."))

    def test_mcp_bidirectional_worker_roundtrip_and_tools(self):
        mcp_tok = self.env["JARVIS_MCP_TOKEN"]
        wrk_tok = self.env["JARVIS_WORKER_TOKEN"]

        # notifications/initialized -> 202
        st, _, _ = self._req(
            "POST",
            "/mcp",
            token=mcp_tok,
            json_body={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        self.assertEqual(st, 202)

        # tools/list returns all 9 tools
        st, _, tools_raw = self._req(
            "POST",
            "/mcp",
            token=mcp_tok,
            json_body={"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        )
        self.assertEqual(st, 200)
        tool_names = {t["name"] for t in json.loads(tools_raw)["result"]["tools"]}
        self.assertTrue({"jarvis_status", "jarvis_list_workers", "jarvis_dispatch_task", "jarvis_get_task", "search", "fetch"}.issubset(tool_names))

        # Worker sends heartbeat
        st, _, _ = self._req(
            "POST",
            "/api/worker/heartbeat",
            token=wrk_tok,
            json_body={
                "worker_id": "lenovo-test",
                "host": "LENOVO-TEST",
                "executors": ["auto", "system_info", "ollama", "codex"],
                "capabilities": {"outbound_only": True, "listening_ports": 0},
            },
        )
        self.assertEqual(st, 200)

        # Memory add & read
        st, _, mem_raw = self._req(
            "POST",
            "/mcp",
            token=mcp_tok,
            json_body={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "jarvis_memory_add", "arguments": {"text": "Canal MCP directo operativo", "category": "mcp"}},
            },
        )
        self.assertEqual(st, 200)
        self.assertFalse(json.loads(mem_raw)["result"]["isError"])

        # Start simulated worker polling in background and dispatch task synchronously via MCP
        worker_done = threading.Event()

        def run_worker():
            while not worker_done.is_set():
                _, _, poll_raw = self._req(
                    "POST",
                    "/api/worker/poll",
                    token=wrk_tok,
                    json_body={"worker_id": "lenovo-test", "host": "LENOVO-TEST", "executors": ["auto", "system_info", "ollama"]},
                )
                task = json.loads(poll_raw).get("task")
                if task:
                    self._req(
                        "POST",
                        "/api/worker/result",
                        token=wrk_tok,
                        json_body={
                            "worker_id": "lenovo-test",
                            "task_id": task["task_id"],
                            "lease_id": task["lease_id"],
                            "status": "completed",
                            "executor_used": "system_info",
                            "exit_code": 0,
                            "output": '{"ping": "pong-from-lenovo"}',
                        },
                    )
                    worker_done.set()
                    return
                worker_done.wait(0.05)

        t = threading.Thread(target=run_worker, daemon=True)
        t.start()

        st, _, disp_raw = self._req(
            "POST",
            "/mcp",
            token=mcp_tok,
            json_body={
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "jarvis_dispatch_task",
                    "arguments": {"agent": "system_info", "prompt": "diagnostico", "wait_seconds": 5},
                },
            },
        )
        t.join(timeout=3)
        self.assertEqual(st, 200)
        sc = json.loads(disp_raw)["result"]["structuredContent"]
        self.assertTrue(sc["completed"])
        self.assertEqual(sc["task"]["status"], "completed")
        self.assertEqual(sc["task"]["output"], '{"ping": "pong-from-lenovo"}')
        task_id = sc["task"]["task_id"]

        # search & fetch work over dispatched tasks
        st, _, srch_raw = self._req(
            "POST",
            "/mcp",
            token=mcp_tok,
            json_body={"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "search", "arguments": {"query": "pong-from-lenovo"}}},
        )
        results = json.loads(srch_raw)["result"]["structuredContent"]["results"]
        self.assertTrue(any(r["id"] == f"task:{task_id}" for r in results))

        st, _, fetch_raw = self._req(
            "POST",
            "/mcp",
            token=mcp_tok,
            json_body={"jsonrpc": "2.0", "id": 6, "method": "tools/call", "params": {"name": "fetch", "arguments": {"id": f"task:{task_id}"}}},
        )
        self.assertIn("pong-from-lenovo", json.loads(fetch_raw)["result"]["structuredContent"]["text"])

        # DELETE /mcp returns 204
        st, _, _ = self._req("DELETE", "/mcp", token=mcp_tok)
        self.assertEqual(st, 204)

    def test_live_heartbeat_survives_stale_gcs_read(self):
        from pmoa import jarvis_mcp

        clock_now = [1000.0]
        app = jarvis_server.JarvisApp(
            env=self.env,
            state_file=self.tmp_path / "gcs_state.json",
            memory_file=self.tmp_path / "gcs_memory.json",
            mcp_clock=lambda: clock_now[0],
        )
        relay = app.mcp_gateway.relay
        relay.bucket = "fake-bucket"
        gcs_snapshot = {
            "workers": {
                "lenovo-1": {
                    "worker_id": "lenovo-1",
                    "host": "LENOVO",
                    "executors": ["auto", "system_info"],
                    "capabilities": {},
                    "status": "idle",
                    "last_heartbeat_ts": 500.0,
                    "last_heartbeat_utc": "1970-01-01T00:08:20Z",
                }
            },
            "tasks": {},
            "oauth_clients": {},
            "used_codes": {},
            "telegram_updates": {},
        }
        gcs_writes = []
        relay._gcs_read = lambda: (json.loads(json.dumps(gcs_snapshot)), 7)
        relay._gcs_write = lambda st, gen: (gcs_writes.append(st) or 8)

        # Prime durable checkpoint time so next poll runs persist=False (RAM heartbeat)
        relay._last_durable_heartbeat_ts = 995.0
        clock_now[0] = 1015.0
        code, _ = app.mcp_gateway.handle_worker_poll({
            "worker_id": "lenovo-1",
            "host": "LENOVO",
            "executors": ["auto", "system_info"],
            "capabilities": {},
        })
        self.assertEqual(code, 200)
        self.assertEqual(len(gcs_writes), 0)

        # 5 seconds later, jarvis_list_workers reads with max_age=2.0 -> forces _gcs_read()
        # Live RAM heartbeat (1015.0) must win over stale GCS snapshot (500.0).
        clock_now[0] = 1020.0
        res = app.mcp_gateway._call_tool("jarvis_list_workers", {})["structuredContent"]
        w = res["workers"][0]
        self.assertTrue(w["online"])
        self.assertEqual(w["heartbeat_age_seconds"], 5)

    def test_slot_busy_rejection_worker_mismatch_dedup_and_lease_extension(self):
        mcp_tok = self.env["JARVIS_MCP_TOKEN"]
        wrk_tok = self.env["JARVIS_WORKER_TOKEN"]

        # Deduplication via dedup_key prevents duplicate active tasks
        st1, _, d1 = self._req(
            "POST",
            "/mcp",
            token=mcp_tok,
            json_body={
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "jarvis_dispatch_task",
                    "arguments": {"agent": "system_info", "prompt": "one", "wait_seconds": 0, "dedup_key": "k-182"},
                },
            },
        )
        self.assertEqual(st1, 200)
        tid1 = json.loads(d1)["result"]["structuredContent"]["task"]["task_id"]

        st2, _, d2 = self._req(
            "POST",
            "/mcp",
            token=mcp_tok,
            json_body={
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {
                    "name": "jarvis_dispatch_task",
                    "arguments": {"agent": "system_info", "prompt": "one-dup", "wait_seconds": 0, "dedup_key": "k-182"},
                },
            },
        )
        self.assertEqual(st2, 200)
        sc2 = json.loads(d2)["result"]["structuredContent"]
        self.assertTrue(sc2["deduplicated"])
        self.assertEqual(sc2["task"]["task_id"], tid1)

        # Second queued task
        _, _, d3 = self._req(
            "POST",
            "/mcp",
            token=mcp_tok,
            json_body={
                "jsonrpc": "2.0",
                "id": 13,
                "method": "tools/call",
                "params": {"name": "jarvis_dispatch_task", "arguments": {"agent": "system_info", "prompt": "two", "wait_seconds": 0}},
            },
        )
        tid2 = json.loads(d3)["result"]["structuredContent"]["task"]["task_id"]

        # Slot 1 claims tid1
        st_p1, _, p1_raw = self._req(
            "POST",
            "/api/worker/poll",
            token=wrk_tok,
            json_body={"worker_id": "lenovo-slot-1", "host": "LENOVO", "executors": ["system_info"], "capabilities": {"slot_index": 1}},
        )
        self.assertEqual(st_p1, 200)
        t1_claimed = json.loads(p1_raw)["task"]
        self.assertEqual(t1_claimed["task_id"], tid1)

        # Polling again with the SAME slot_id returns slot_busy and leaves tid2 queued for slot 2
        st_p1_dup, _, p1_dup_raw = self._req(
            "POST",
            "/api/worker/poll",
            token=wrk_tok,
            json_body={"worker_id": "lenovo-slot-1", "host": "LENOVO", "executors": ["system_info"], "capabilities": {"slot_index": 1}},
        )
        self.assertEqual(st_p1_dup, 200)
        p1_dup = json.loads(p1_dup_raw)
        self.assertIsNone(p1_dup["task"])
        self.assertEqual(p1_dup["reason"], "slot_busy")

        # Heartbeat keepalive extends lease without overwriting slot running state
        old_lease_until = t1_claimed["leased_until_ts"]
        self._req(
            "POST",
            "/api/worker/heartbeat",
            token=wrk_tok,
            json_body={"worker_id": "lenovo-slot-1", "host": "LENOVO", "status": f"running:{tid1}", "executors": ["system_info"]},
        )
        t1_after_hb = self.app.mcp_gateway.relay.read()["tasks"][tid1]
        self.assertGreaterEqual(t1_after_hb["leased_until_ts"], old_lease_until)

        # Slot 2 claims tid2 cleanly
        st_p2, _, p2_raw = self._req(
            "POST",
            "/api/worker/poll",
            token=wrk_tok,
            json_body={"worker_id": "lenovo-slot-2", "host": "LENOVO", "executors": ["system_info"], "capabilities": {"slot_index": 2}},
        )
        self.assertEqual(st_p2, 200)
        self.assertEqual(json.loads(p2_raw)["task"]["task_id"], tid2)

        # Slot 2 cannot report result for tid1 owned by Slot 1
        st_bad, _, bad_raw = self._req(
            "POST",
            "/api/worker/result",
            token=wrk_tok,
            json_body={"worker_id": "lenovo-slot-2", "task_id": tid1, "lease_id": t1_claimed["lease_id"], "status": "completed", "output": "hijack"},
        )
        self.assertEqual(st_bad, 409)
        self.assertEqual(json.loads(bad_raw)["error"], "worker_mismatch")


if __name__ == "__main__":
    unittest.main()
