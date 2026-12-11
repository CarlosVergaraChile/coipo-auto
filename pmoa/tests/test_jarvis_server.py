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
        self.created_issues = []
        self.dispatched = []
        self.gist_memory_store = {}
        self.actions_performed = []

        def fake_ask(prompt, env=None, system_instruction=None):
            self.prompts.append((prompt, system_instruction))
            if "recuerda" in prompt.lower():
                return (
                    "Entendido, lo tendré presente.\n"
                    "[[MEMORIA: preferencia | Responder en español con foco ejecutivo]]"
                )
            return f"Respuesta Gemini simulada para: {prompt}"

        def fake_ask_json(prompt, schema, env=None, system_instruction=None):
            return {
                "title": "Agregar exportación Markdown",
                "summary": "Permitir exportar resultados en Markdown desde JARVIS.",
                "acceptance_criteria": ["Botón visible en resultados", "Pruebas unitarias en verde"],
                "target_files": ["jarvis/app.js", "HealthEye/hack.py"],
            }

        def fake_overview(env=None):
            return {
                "decisions": [
                    {
                        "id": "PR-56",
                        "title": "Aprobar/revisar PR #56: JARVIS v0.2 live",
                        "status": "review_required",
                        "url": "https://github.com/CarlosVergaraChile/coipo-auto/pull/56",
                        "body": "Cuerpo PR 56",
                        "comments": ["Comentario PR"],
                        "obsolete_evidence": ""
                    },
                    {
                        "id": "PR-56-dup",
                        "title": "Aprobar/revisar PR #56: JARVIS v0.2 live",
                        "status": "review_required",
                        "url": "https://github.com/CarlosVergaraChile/coipo-auto/pull/56",
                        "body": "Cuerpo duplicado",
                        "comments": ["Comentario dup"],
                        "references": ["PR-57"]
                    }
                ],
                "work_items": [
                    {
                        "id": "ISSUE-53",
                        "title": "JARVIS v0.2",
                        "status": "open",
                        "url": "https://github.com/CarlosVergaraChile/coipo-auto/issues/53",
                        "body": "Cuerpo issue obsoleto con nota de deprecado",
                        "comments": ["obsoleto"],
                        "obsolete_evidence": "Evidencia de obsolescencia detectada"
                    }
                ],
            }

        def fake_github_action(action, item_id, comment="", env=None):
            self.actions_performed.append((action, item_id, comment))
            return {"ok": True, "action": action, "item_id": item_id}

        def fake_create_issue(title, body, labels=None, env=None):
            issue = {
                "number": 99,
                "title": title,
                "url": "https://github.com/CarlosVergaraChile/coipo-auto/issues/99",
            }
            self.created_issues.append((title, body, labels))
            return issue

        def fake_dispatch(workflow_file, inputs=None, ref="main", env=None):
            self.dispatched.append((workflow_file, inputs, ref))
            return True

        def fake_load_gist(env=None):
            return self.gist_memory_store.get("data")

        def fake_save_gist(memory_data, env=None):
            self.gist_memory_store["data"] = memory_data
            return True

        self.app = jarvis_server.JarvisApp(
            env={
                "JARVIS_ACCESS_TOKEN": "clave-prueba-segura",
                "GEMINI_API_KEY": "fake-key",
                "JARVIS_GITHUB_TOKEN": "ghp-fake-token",
            },
            state_file=self.tmp_path / "state.json",
            memory_file=self.tmp_path / "memory.json",
            ask_fn=fake_ask,
            ask_json_fn=fake_ask_json,
            github_overview_fn=fake_overview,
            github_create_issue_fn=fake_create_issue,
            github_dispatch_fn=fake_dispatch,
            load_gist_fn=fake_load_gist,
            save_gist_fn=fake_save_gist,
            github_action_fn=fake_github_action,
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
        self.assertTrue(data["github_connected"])

        status, _, data = self.request_json("POST", "/api/ask", {"prompt": "Hola"})
        self.assertEqual(status, 401)
        self.assertEqual(data["error"], "unauthorized")

    def test_login_ask_auto_memory_crud_and_cors(self):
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
        fact_id = mem["entry"]["id"]

        status, _, res = self.request_json(
            "POST",
            "/api/ask",
            {"prompt": "Recuerda que prefiero foco ejecutivo"},
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(res["result"]["answer"], "Entendido, lo tendré presente.")
        self.assertEqual(len(res["learned_memory"]), 1)
        self.assertIn("Priorizar JARVIS v0.2 en Hostinger", self.prompts[0][1])
        self.assertIn("America/Santiago", self.prompts[0][1])
        self.assertIn("ISSUE-53", self.prompts[0][1])
        self.assertIn("PR-56", self.prompts[0][1])

        status, _, mem_list = self.request_json("GET", "/api/memory", token=token)
        self.assertEqual(status, 200)
        self.assertEqual(len(mem_list["facts"]), 2)

        status, _, deleted = self.request_json("POST", "/api/memory/delete", {"id": fact_id}, token=token)
        self.assertEqual(status, 200)
        self.assertEqual(len(deleted["facts"]), 1)

        status, _, state = self.request_json(
            "GET",
            "/api/state",
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(state["decisions"][0]["id"], "PR-56")
        self.assertEqual(state["work_items"][0]["id"], "ISSUE-53")
        self.assertEqual(state["work_items"][0]["obsolete_evidence"], "Evidencia de obsolescencia detectada")

    def test_github_action_endpoint(self):
        _, _, login = self.request_json(
            "POST", "/api/login", {"passcode": "clave-prueba-segura"})
        token = login["token"]

        status, _, res = self.request_json(
            "POST",
            "/api/github/action",
            {"action": "merge", "item_id": "PR-56"},
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertTrue(res["ok"])
        self.assertEqual(self.actions_performed[0], ("merge", "PR-56", ""))

    def test_improve_filters_unsafe_files_and_dispatches_github(self):
        _, _, login = self.request_json(
            "POST", "/api/login", {"passcode": "clave-prueba-segura"})
        token = login["token"]

        status, _, imp = self.request_json(
            "POST",
            "/api/improve",
            {"prompt": "Agrega botón para exportar resultados en Markdown"},
            token=token,
        )
        self.assertEqual(status, 200)
        self.assertTrue(imp["github_connected"])
        self.assertEqual(imp[
                         "issue"]["number"], 99)
        self.assertTrue(imp["workflow_dispatched"])
        self.assertEqual(
            imp["plan"]["target_files"], ["jarvis/app.js"])
        self.assertEqual(self.created_issues[0][2], ["jarvis:improve"])
        self.assertEqual(self.dispatched[0][0], "jarvis-self-improve.yml")


if __name__ == "__main__":
    unittest.main()
