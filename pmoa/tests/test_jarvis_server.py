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
                "JARVIS_RESEARCH_VERIFIED_NO_COST": "gemini",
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
            relay_file=self.tmp_path / "relay.json",
            opportunities_file=self.tmp_path / "opportunities.json",
            deliverables_root=self.tmp_path / "deliverables",
            kaizen_history_file=self.tmp_path / "kaizen_history.json",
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

    def test_ask_does_not_call_gemini_with_only_a_key(self):
        from unittest.mock import Mock
        unexpected_call = Mock()

        self.app.env = {"GEMINI_API_KEY": "fake-key"}
        self.app.ask_fn = unexpected_call
        status, data = self.app.handle_ask({"prompt": "Hola"})
        self.assertEqual(status, 200)
        unexpected_call.assert_not_called()
        self.assertEqual(data["result"]["mode"], "local")
        self.assertIn("verificar repositorio", data["result"]["answer"])

    def test_provider_failure(self):
        self.app.ask_fn = lambda *a, **kw: 1 / 0
        status, data = self.app.handle_ask({"prompt": "pendientes"})
        self.assertEqual(status, 200)
        self.assertIn("Estado actual", data["result"]["answer"])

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

    def test_improve_opens_unlabeled_issue_without_triggering_workflow(self):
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
        self.assertFalse(imp["workflow_dispatched"])
        self.assertEqual(
            imp["plan"]["target_files"], ["jarvis/app.js", "pmoa/jarvis_server.py"])
        self.assertEqual(self.created_issues[0][2], [])
        self.assertEqual(self.dispatched, [])

    def test_mission_endpoints_require_auth_and_manage_opportunities_deliverables(self):
        # Unauthenticated rejection
        st, _, _ = self.request_json("GET", "/api/mission")
        self.assertEqual(st, 401)
        st, _, _ = self.request_json("POST", "/api/mission/run", {"command": "mission_status"})
        self.assertEqual(st, 401)

        _, _, login = self.request_json("POST", "/api/login", {"passcode": "clave-prueba-segura"})
        token = login["token"]

        # GET /api/mission uses read-only portfolio fallback when opportunities.json does not exist yet
        st, _, overview = self.request_json("GET", "/api/mission", token=token)
        self.assertEqual(st, 200)
        self.assertTrue(overview["ok"])
        self.assertEqual(overview["identity"], "JARVIS (COIPO)")
        self.assertEqual(overview["opportunities_source"], "portfolio_readonly_fallback")
        self.assertGreaterEqual(len(overview["opportunities"]), 5)
        self.assertFalse((self.tmp_path / "opportunities.json").exists())

        # Invalid command rejected with 400
        st, _, bad_cmd = self.request_json("POST", "/api/mission/run", {"command": "rm -rf /"}, token=token)
        self.assertEqual(st, 400)
        self.assertIn("unsupported_mission_ops_command", bad_cmd["error"])

        # Run offline opportunity scan & build HEC product package via POST /api/mission/run
        st, _, scan_res = self.request_json("POST", "/api/mission/run", {"command": "scan_opportunities_offline"}, token=token)
        self.assertEqual(st, 200)
        self.assertTrue(scan_res["ok"])
        self.assertEqual(scan_res["executed_via"], "local_controller")

        st, _, build_res = self.request_json("POST", "/api/mission/run", {"command": "build_product:opp-hec-healtheye-qxflow"}, token=token)
        self.assertEqual(st, 200)
        self.assertTrue(build_res["ok"])
        self.assertTrue(build_res["result"]["package"]["ok"])

        # Read deliverable brief and reject unsafe file/id requests
        st, _, brief_res = self.request_json(
            "GET",
            "/api/mission/deliverable?opportunity_id=opp-hec-healtheye-qxflow&file=opportunity-brief.md",
            token=token,
        )
        self.assertEqual(st, 200)
        self.assertIn("Hospital El Carmen de Maipú", brief_res["content"])

        st, _, bad_file = self.request_json(
            "GET",
            "/api/mission/deliverable?opportunity_id=opp-hec-healtheye-qxflow&file=../secret.txt",
            token=token,
        )
        self.assertEqual(st, 400)
        self.assertEqual(bad_file["error"], "unsupported_deliverable_file")



class JarvisOverviewTest(unittest.TestCase):
    def test_overview_keeps_action_ids_bounds_comments_and_requires_metadata(self):
        from pmoa.jarvis_github import fetch_repo_overview
        calls = []
        base = {"title": "Mismo título", "body": "No está obsoleto. " + "X" * 5000}
        class Response:
            status = 200
            def __init__(self, payload):
                self.payload = payload
            def read(self, size):
                return json.dumps(self.payload).encode()
            def __enter__(self):
                return self
            def __exit__(self, *exc):
                pass
        def transport(req, timeout):
            url = req.full_url
            calls.append((url, timeout))
            if "/comments?" in url:
                return Response([{"body": "Y" * 2000}] * 5)
            if "/pulls?" in url:
                return Response([dict(base, number=1), dict(base, number=2)])
            return Response([dict(base, number=n) for n in (3, 4, 5)] +
                            [dict(base, number=6, state="closed"),
                             dict(base, number=7, pull_request={}),
                             dict(base, number=8, labels=[{"name": "superseded"}])])
        result = fetch_repo_overview({"JARVIS_GITHUB_TOKEN": "dummy"}, transport=transport)
        self.assertEqual([r["id"] for r in result["decisions"]], ["PR-1", "PR-2"])
        self.assertEqual([r["id"] for r in result["work_items"]], ["ISSUE-3", "ISSUE-4", "ISSUE-5", "ISSUE-8"])
        self.assertEqual(result["decisions"][0]["references"], ["PR-2"])
        self.assertEqual(result["work_items"][0]["references"], ["ISSUE-4", "ISSUE-5"])
        row = result["decisions"][0]
        self.assertEqual(row["obsolete_evidence"], "")
        self.assertEqual(result["work_items"][-1]["obsolete_evidence"], "Etiqueta de GitHub: superseded")
        self.assertEqual((len(row["body"]), len(row["comments"]), len(row["comments"][0])), (4000, 3, 1000))
        self.assertEqual([timeout for url, timeout in calls if "/comments?" in url], [2] * 4)

    def test_github_text_never_enters_system_prompt_and_gist_disabled(self):
        from pmoa import jarvis_github
        hostile = {"id": "PR-24", "title": "marker_github_title", "body": "marker_github_body",
                   "comments": ["marker_github_comment"], "status": "marker_github_status"}
        instruction = jarvis_server.build_system_instruction({}, {"decisions": [hostile]})
        self.assertIn("PR-24", instruction)
        self.assertNotIn("marker_github", instruction)
        def forbidden(*args, **kwargs):
            raise AssertionError("disabled Gist touched the transport")
        self.assertFalse(jarvis_github.save_memory_to_gist({}, {"JARVIS_GITHUB_TOKEN": "dummy"}, forbidden))
        self.assertIsNone(jarvis_github.load_memory_from_gist({"JARVIS_GITHUB_TOKEN": "dummy"}, forbidden))

    def test_empty_live_overview_does_not_restore_stale_items(self):
        from types import SimpleNamespace
        app = SimpleNamespace(env={}, github_configured=lambda: True,
                              github_overview_fn=lambda env: {"decisions": [], "work_items": []})
        handler = next(c for c in vars(jarvis_server).values()
                       if isinstance(c, type) and "_live_github_state" in c.__dict__)
        self.assertEqual(handler._live_github_state(app, {"decisions": [1], "work_items": [2]}),
                         ([], [], None))

if __name__ == "__main__":
    unittest.main()
