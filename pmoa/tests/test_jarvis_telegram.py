from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from pmoa import jarvis_server, jarvis_telegram
from pmoa.scripts import sync_telegram_secret


class _FakeTelegramResponse:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class JarvisTelegramTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)
        self.sent_messages = []

        def fake_telegram_transport(req, timeout=15):
            if req.full_url.endswith("/getMe"):
                return _FakeTelegramResponse({
                    "ok": True,
                    "result": {"id": 9070642947, "username": "COIPO_JARVIS_bot", "first_name": "COIPO JARVIS"},
                })
            body = json.loads(req.data.decode("utf-8"))
            self.sent_messages.append((req.full_url, body))
            return _FakeTelegramResponse({"ok": True, "result": {"message_id": len(self.sent_messages)}})

        self.fake_transport = fake_telegram_transport
        self.env = {
            "JARVIS_ACCESS_TOKEN": "master-pass",
            "JARVIS_SIGNING_SECRET": "signing-secret-telegram-test-1234",
            "JARVIS_TELEGRAM_BOT_TOKEN": "9070642947:synthetic_token_abcdefghijklmnopqrstuvwxyz123",
            "JARVIS_TELEGRAM_WEBHOOK_SECRET": "synthetic-webhook-secret-xyz",
            "JARVIS_TELEGRAM_ALLOWED_USER_IDS": "111222333",
            "JARVIS_TELEGRAM_ALLOWED_CHAT_IDS": "111222333,-100999",
        }
        self.app = jarvis_server.JarvisApp(
            env=self.env,
            state_file=self.tmp_path / "state.json",
            memory_file=self.tmp_path / "memory.json",
            relay_file=self.tmp_path / "relay.json",
            telegram_transport=fake_telegram_transport,
        )
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), jarvis_server.make_handler(self.app))
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.opener = build_opener(ProxyHandler({}))

    def _post_webhook(self, payload, secret="synthetic-webhook-secret-xyz"):
        hdrs = {"Content-Type": "application/json"}
        if secret is not None:
            hdrs["X-Telegram-Bot-Api-Secret-Token"] = secret
        req = Request(
            f"{self.base}/api/telegram/webhook",
            data=json.dumps(payload).encode("utf-8"),
            headers=hdrs,
            method="POST",
        )
        try:
            with self.opener.open(req, timeout=5) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_webhook_secret_allowlist_and_fail_closed(self):
        # Wrong webhook secret rejected
        st, _ = self._post_webhook({"update_id": 1}, secret="wrong")
        self.assertEqual(st, 401)
        self.assertEqual(self.sent_messages, [])

        # Missing webhook secret configuration fails closed (503)
        orig_secret = self.env.pop("JARVIS_TELEGRAM_WEBHOOK_SECRET")
        try:
            st, data = self._post_webhook({"update_id": 1}, secret=orig_secret)
            self.assertEqual(st, 503)
            self.assertEqual(data["error"], "telegram_webhook_secret_not_configured")
        finally:
            self.env["JARVIS_TELEGRAM_WEBHOOK_SECRET"] = orig_secret

        # Unauthorized sender ignored with zero replies
        st, data = self._post_webhook({
            "update_id": 100,
            "message": {"from": {"id": 999999}, "chat": {"id": 111222333}, "text": "/estado"},
        })
        self.assertEqual(st, 200)
        self.assertEqual(data["ignored"], "unauthorized_sender")
        self.assertEqual(self.sent_messages, [])

        # Empty allowlist also fails closed
        orig_u = self.env.pop("JARVIS_TELEGRAM_ALLOWED_USER_IDS")
        orig_c = self.env.pop("JARVIS_TELEGRAM_ALLOWED_CHAT_IDS")
        try:
            st, data = self._post_webhook({
                "update_id": 101,
                "message": {"from": {"id": 111222333}, "chat": {"id": 111222333}, "text": "/estado"},
            })
            self.assertEqual(st, 200)
            self.assertEqual(data["ignored"], "unauthorized_sender")
        finally:
            self.env["JARVIS_TELEGRAM_ALLOWED_USER_IDS"] = orig_u
            self.env["JARVIS_TELEGRAM_ALLOWED_CHAT_IDS"] = orig_c

    def test_deduplication_and_institutional_routing(self):
        # Register a synthetic online worker first
        self.app.mcp_gateway.handle_worker_heartbeat({
            "worker_id": "lenovo-syn",
            "host": "LENOVO-SYN",
            "executors": ["auto", "system_info", "ollama"],
            "capabilities": {"outbound_only": True},
        })

        update = {
            "update_id": 5001,
            "message": {"from": {"id": 111222333}, "chat": {"id": 111222333}, "text": "/estado"},
        }
        st, res = self._post_webhook(update)
        self.assertEqual(st, 200)
        self.assertTrue(res["delivered"])
        self.assertIn("Workers online: 1 (lenovo-syn)", self.sent_messages[-1][1]["text"])

        # Duplicate update_id ignored idempotently
        st_dup, res_dup = self._post_webhook(update)
        self.assertEqual(st_dup, 200)
        self.assertTrue(res_dup["duplicate"])
        self.assertEqual(len(self.sent_messages), 1)

        # /recordar + /memoria
        st_m, _ = self._post_webhook({
            "update_id": 5002,
            "message": {"from": {"id": 111222333}, "chat": {"id": 111222333}, "text": "/recordar Regla sintetica COIPO"},
        })
        self.assertEqual(st_m, 200)
        st_r, _ = self._post_webhook({
            "update_id": 5003,
            "message": {"from": {"id": 111222333}, "chat": {"id": 111222333}, "text": "/memoria"},
        })
        self.assertEqual(st_r, 200)
        self.assertIn("Regla sintetica COIPO", self.sent_messages[-1][1]["text"])

        # /task dispatches cleanly without blocking webhook timeout
        self.app.telegram_bridge.task_wait_seconds = 0.0
        st_t, _ = self._post_webhook({
            "update_id": 5004,
            "message": {"from": {"id": 111222333}, "chat": {"id": -100999}, "text": "/task ollama Hola"},
        })
        self.assertEqual(st_t, 200)
        self.assertIn("TASK-", self.sent_messages[-1][1]["text"])

    def test_chunk_text_and_secret_extractor(self):
        chunks = jarvis_telegram.chunk_text("a" * 8500)
        self.assertEqual([len(c) for c in chunks], [4000, 4000, 500])

        tok = sync_telegram_secret.extract_bot_token("BotFather token:\n9070642947:ABCdefGHI_1234567890-abcdefGHIJK123\n")
        self.assertTrue(tok.startswith("9070642947:"))
        meta = sync_telegram_secret.verify_bot_token(tok, transport=self.fake_transport)
        self.assertEqual(meta["username"], "COIPO_JARVIS_bot")


if __name__ == "__main__":
    unittest.main()
