from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from pmoa import jarvis_server


class JarvisServerTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)
        self.prompts = []

        def fake_ask(prompt, env=None, system_instruction=None):
            self.prompts.append((prompt, system_instruction))
            return f"Respuesta Gemini simulada para: {prompt}"

        self.app = jarvis_server.JarvisApp(
            env={"JARVIS_ACCESS_TOKEN": "clave-prueba-segura", "GEMINI_API_KEY": "fake-key"},
            state_file=self.tmp_path / "state.json",
            memory_file=self.tmp_path / "memory.json",
            ask_fn=fake_ask,
        )
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), jarvis_server.make_handler(self.app))
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.server.server_close)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"

    def request_json(self, method, path, body=None, token=None, origin=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if origin:
            headers["Origin"] = origin
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = Request(self.base + path, data=data, headers=headers, method=method)
        try:
            with urlopen(req, timeout=5) as resp:
                return resp.status, dict(resp.headers), json.loads(resp.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, dict(exc.headers), json.loads(exc.read().decode("utf-8"))

    def test_health_and_unauthenticated_rejection(self):
        status, _, data = self.request_json("GET", "/health")
        self.assertEqual(status, 200)
        self.assertTrue(data["ok"])
        self.assertTrue(data["gemini_configured"])

        status, _, data = self.request_json("POST", "/api/ask", {"prompt": "Hola"})
        self.assertEqual(status, 401)
        self.assertEqual(data["error"], "unauthorized")

    def test_login_ask_memory_and_cors_allowlist(self):
        status, _, bad = self.request_json("POST", "/api/login", {"passcode": "incorrecta"})
        self.assertEqual(status, 401)
        self.assertEqual(bad["error"], "invalid_credentials")

        status, headers, login = self.request_json(
            "POST",
            "/api/login",
            {"passcode": "clave-prueba-segura"},
            origin="https://carlosvergaradelrio.online",
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Access-Control-Allow-Origin"), "https://carlosvergaradelrio.online")
        token = login["token"]

        status, _, mem = self.request_json(
            "POST",
            "/api/memory",
            {"category": "proyecto", "text": "Priorizar JARVIS v0.2 en Hostinger"},
            token=token,
        )
        self.assertEqual(status, 200)

        status, _, res = self.request_json(
            "POST",
            "/api/ask",
            {"prompt": "¿Cuál es la prioridad actual?"},
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertIn("Respuesta Gemini simulada", res["result"]["answer"])
        self.assertIn("Priorizar JARVIS v0.2 en Hostinger", self.prompts[0][1])

        status, _, state = self.request_json("GET", "/api/state", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(len(state["results"]), 1)
        self.assertEqual(state["memory_count"], 1)


if __name__ == "__main__":
    unittest.main()
