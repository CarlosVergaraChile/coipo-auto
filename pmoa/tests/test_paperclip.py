"""Loopback HTTP and two-agent mailbox coordination tests for pmoa.paperclip."""

from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4
import unittest

from pmoa import agent_heartbeat, jarvis_mailbox_worker, paperclip


class PersistentPaperclipState:
    """Thread-safe persistent Paperclip 2026.1207.0 REST state for loopback tests."""

    def __init__(self, db_path):
        self.db_path = Path(db_path)
        self.lock = threading.Lock()
        if self.db_path.exists():
            self.data = json.loads(self.db_path.read_text(encoding="utf-8"))
        else:
            self.data = {"companies": {}, "agents": {}, "issues": {}}
            self._save()

    def _save(self):
        self.db_path.write_text(json.dumps(self.data), encoding="utf-8")


def start_paperclip_server(db_path):
    state = PersistentPaperclipState(db_path)

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, payload):
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _read_json(self):
            length = int(self.headers.get("Content-Length") or 0)
            return json.loads(self.rfile.read(length)) if length else {}

        def do_GET(self):
            parsed = urlsplit(self.path)
            parts = [p for p in parsed.path.split("/") if p]
            if parts == ["api", "health"]:
                return self._send(200, {"status": "ok", "version": "2026.1207.0"})
            with state.lock:
                if len(parts) == 4 and parts[:2] == ["api", "companies"] and parts[3] == "agents":
                    cid = parts[2]
                    return self._send(200, [a for a in state.data["agents"].values() if a["companyId"] == cid])
                if len(parts) == 4 and parts[:2] == ["api", "companies"] and parts[3] == "issues":
                    cid = parts[2]
                    q = (parse_qs(parsed.query).get("q") or [""])[0]
                    items = [i for i in state.data["issues"].values() if i["companyId"] == cid and q in i["title"]]
                    return self._send(200, items)
                if len(parts) == 3 and parts[:2] == ["api", "issues"]:
                    issue = state.data["issues"].get(parts[2])
                    return self._send(200, issue) if issue else self._send(404, {"error": "not_found"})
            return self._send(404, {"error": "not_found"})

        def do_POST(self):
            parts = [p for p in urlsplit(self.path).path.split("/") if p]
            body = self._read_json()
            with state.lock:
                if parts == ["api", "companies"]:
                    cid = str(uuid4())
                    company = {"id": cid, "name": body["name"]}
                    state.data["companies"][cid] = company
                    state._save()
                    return self._send(201, company)
                if len(parts) == 4 and parts[:2] == ["api", "companies"] and parts[3] == "agents":
                    aid = str(uuid4())
                    agent = {"id": aid, "companyId": parts[2], "name": body["name"]}
                    state.data["agents"][aid] = agent
                    state._save()
                    return self._send(201, agent)
                if len(parts) == 4 and parts[:2] == ["api", "companies"] and parts[3] == "issues":
                    iid = str(uuid4())
                    issue = {
                        "id": iid,
                        "companyId": parts[2],
                        "title": body["title"],
                        "status": body.get("status", "todo"),
                        "priority": body.get("priority", "medium"),
                        "description": body.get("description", ""),
                        "assigneeAgentId": None,
                    }
                    state.data["issues"][iid] = issue
                    state._save()
                    return self._send(201, issue)
                if len(parts) == 4 and parts[:2] == ["api", "issues"] and parts[3] == "checkout":
                    issue = state.data["issues"].get(parts[2])
                    if not issue:
                        return self._send(404, {"error": "not_found"})
                    if issue["status"] not in body.get("expectedStatuses", ["todo"]):
                        return self._send(409, {"error": "already_checked_out"})
                    issue["status"] = "in_progress"
                    issue["assigneeAgentId"] = body["agentId"]
                    state._save()
                    return self._send(200, issue)
                if len(parts) == 4 and parts[:2] == ["api", "issues"] and parts[3] == "release":
                    issue = state.data["issues"].get(parts[2])
                    if not issue:
                        return self._send(404, {"error": "not_found"})
                    issue["status"] = "todo"
                    issue["assigneeAgentId"] = None
                    state._save()
                    return self._send(200, issue)
            return self._send(404, {"error": "not_found"})

        def do_PATCH(self):
            parts = [p for p in urlsplit(self.path).path.split("/") if p]
            body = self._read_json()
            with state.lock:
                if len(parts) == 3 and parts[:2] == ["api", "issues"]:
                    issue = state.data["issues"].get(parts[2])
                    if not issue:
                        return self._send(404, {"error": "not_found"})
                    for key in ("status", "priority"):
                        if key in body:
                            issue[key] = body[key]
                    state._save()
                    return self._send(200, issue)
            return self._send(404, {"error": "not_found"})

        def log_message(self, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, thread, f"http://127.0.0.1:{server.server_port}/api"


class PaperclipVerificationTests(unittest.TestCase):
    def test_loopback_guard_rejects_external_urls(self):
        with self.assertRaises(ValueError):
            paperclip._resolve_api_url("https://example.com/api")
        with self.assertRaises(ValueError):
            paperclip._resolve_api_url("http://10.0.0.5:3100/api")
        self.assertEqual(paperclip._resolve_api_url("http://127.0.0.1:3100/api/"), "http://127.0.0.1:3100/api")

    def test_smoke_two_agent_coordination_and_restart_persistence(self):
        with TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "paperclip.json"
            srv, thread, base_url = start_paperclip_server(db_path)
            try:
                health = paperclip.api("/health", base_url=base_url)
                self.assertEqual(health["status"], "ok")
                self.assertEqual(health["version"], "2026.1207.0")

                company_id = paperclip.provision("COIPO TEST", base_url=base_url)
                board = paperclip.Board(company_id, base_url=base_url)

                record = {"issue_number": 104, "attempt": 1}
                ticket = board.claim(record, {"priority": "low"})
                self.assertEqual(ticket["status"], "in_progress")
                ticket = board.claim({**record, "attempt": 2}, {"priority": "critical"})
                self.assertEqual(ticket["priority"], "critical")
                board.release(ticket["id"])

                def compete(agent):
                    try:
                        return paperclip.api(
                            "/issues/" + ticket["id"] + "/checkout",
                            {"agentId": board.agents[agent], "expectedStatuses": ["todo"]},
                            base_url=base_url,
                        )["status"]
                    except HTTPError as exc:
                        if exc.code != 409:
                            raise
                        return "conflict"

                with ThreadPoolExecutor(2) as pool:
                    self.assertEqual(sorted(pool.map(compete, ["gemini", "codex"])), ["conflict", "in_progress"])

                from pmoa.tests.test_jarvis_mailbox import MailboxE2E
                fixture = MailboxE2E()
                fixture.setUp()
                gate = threading.Barrier(2)

                def verify():
                    gate.wait(timeout=5)
                    return fixture.verify()

                worker = fixture.worker(verify)
                worker.board = board
                first, second = fixture.send("first"), fixture.send("second")
                board.dispatch(worker, [first, second])
                worker.process(*fixture.send("first"))
                self.assertEqual(fixture.calls, 2)

                persisted_ids = []
                for number, _ in (first, second):
                    reports = fixture.reports(number)
                    self.assertEqual([r["status"] for r in reports], ["accepted", "completed"])
                    pid = reports[-1]["evidence"]["paperclip_id"]
                    persisted_ids.append(pid)
                    self.assertEqual(paperclip.api("/issues/" + pid, base_url=base_url)["status"], "done")
            finally:
                srv.shutdown()
                thread.join()
                srv.server_close()

            # Restart server against persisted DB and confirm state survived
            srv2, thread2, base_url2 = start_paperclip_server(db_path)
            try:
                for pid in persisted_ids:
                    self.assertEqual(paperclip.api("/issues/" + pid, base_url=base_url2)["status"], "done")
            finally:
                srv2.shutdown()
                thread2.join()
                srv2.server_close()

    def test_custom_and_none_agent_and_fence_loss_release_and_heartbeat(self):
        with TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "paperclip.json"
            srv, thread, base_url = start_paperclip_server(db_path)
            try:
                company_id = paperclip.provision("COIPO AGENTS", base_url=base_url)
                board = paperclip.Board(company_id, base_url=base_url)

                # None agent falls back safely to github-actions; antigravity auto-provisions
                t_none = board.claim({"issue_number": 201, "attempt": 1, "agent": None}, {})
                self.assertEqual(t_none["status"], "in_progress")
                t_anti = board.claim({"issue_number": 202, "attempt": 1, "agent": "antigravity"}, {})
                self.assertEqual(t_anti["status"], "in_progress")
                self.assertIn("antigravity", board.agents)

                # HeartbeatRegistry + Board two-agent coordination
                now = [100.0]
                hb = agent_heartbeat.HeartbeatRegistry(clock=lambda: now[0])
                hb.register_heartbeat("gemini", ttl_seconds=30)
                hb.register_heartbeat("codex", ttl_seconds=30)
                lease = hb.acquire_lease("gemini", "COIPO GitHub #164", ttl_seconds=10, request_id="req-164")
                self.assertIsNotNone(lease)
                self.assertIsNone(hb.acquire_lease("codex", "COIPO GitHub #164", ttl_seconds=10))
                self.assertTrue(hb.release_lease(lease["lease_id"], lease["fence"]))

                # Fence loss during Worker.process releases Paperclip ticket instead of leaving in_progress
                from pmoa.tests.test_jarvis_mailbox import MailboxE2E
                fixture = MailboxE2E()
                fixture.setUp()
                number, body = fixture.send("lost-fence")

                def expire_mid_run():
                    fixture.now += jarvis_mailbox_worker.LEASE_SECONDS + 5
                    key = jarvis_mailbox_worker.request_key(number, body)
                    fixture.worker()._reserve(key, number, body, "newer-fence")
                    return fixture.verify()

                worker = fixture.worker(expire_mid_run)
                worker.board = board
                worker.process(number, body)
                matches = paperclip.api(f"/companies/{company_id}/issues?q=COIPO%20GitHub%20%23{number}", base_url=base_url)
                self.assertEqual(matches[0]["status"], "todo")
            finally:
                srv.shutdown()
                thread.join()
                srv.server_close()


if __name__ == "__main__":
    unittest.main()
