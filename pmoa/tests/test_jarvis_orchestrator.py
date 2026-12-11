import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pmoa import jarvis_gemini
from pmoa import jarvis_orchestrator
from pmoa import jarvis_server
from pmoa import jarvis_sources


class _FakeResp:
    def __init__(self, payload):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self, _limit=None):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class JarvisOrchestratorTests(unittest.TestCase):
    def test_gemini_web_search_grounding_extracts_sources(self):
        seen_payloads = []

        def fake_transport(req, timeout=30):
            seen_payloads.append(json.loads(req.data.decode("utf-8")))
            return _FakeResp({
                "candidates": [{
                    "content": {"parts": [{"text": "Resumen de mercado en Chile."}]},
                    "groundingMetadata": {
                        "groundingChunks": [
                            {"web": {"uri": "https://example.com/report", "title": "Informe 2026"}},
                        ]
                    },
                }]
            })

        res = jarvis_gemini.ask_with_sources(
            "Estudio de mercado",
            env={"GEMINI_API_KEY": "fake-key"},
            transport=fake_transport,
        )
        self.assertEqual(seen_payloads[0].get("tools"), [{"google_search": {}}])
        self.assertEqual(res["text"], "Resumen de mercado en Chile.")
        self.assertEqual(res["sources"], [{"title": "Informe 2026", "url": "https://example.com/report"}])

    def test_sources_reports_unconfigured_without_faking(self):
        res = jarvis_sources.gather_sources("HealthEye", env={})
        self.assertEqual(res["active_sources"], [])
        self.assertEqual(set(res["unconfigured_sources"]), {"Google Drive", "OneDrive", "Dropbox"})

        def fake_transport(req, timeout=12):
            if "googleapis.com/drive" in req.full_url:
                return _FakeResp({"files": [{"name": "Plan.docx", "webViewLink": "https://drive.google.com/file/d/1"}]})
            return _FakeResp({})

        res2 = jarvis_sources.gather_sources("Plan", env={"GOOGLE_DRIVE_TOKEN": "tok"}, transport=fake_transport)
        self.assertEqual(res2["active_sources"], ["Google Drive"])
        self.assertEqual(res2["items"][0]["title"], "Plan.docx")

    def test_google_drive_oauth_refresh_token(self):
        oauth_env = {
            "GOOGLE_DRIVE_CLIENT_ID": "cid",
            "GOOGLE_DRIVE_CLIENT_SECRET": "csec",
            "GOOGLE_DRIVE_REFRESH_TOKEN": "rtok",
        }
        self.assertTrue(jarvis_sources.capabilities(oauth_env)["google_drive"])

        def fake_transport(req, timeout=12):
            if "oauth2.googleapis.com/token" in req.full_url:
                return _FakeResp({"access_token": "fresh-ya29"})
            if "googleapis.com/drive" in req.full_url:
                self.assertEqual(req.headers.get("Authorization"), "Bearer fresh-ya29")
                return _FakeResp({"files": [{"name": "Estrategia.pdf", "webViewLink": "https://drive.google.com/file/d/2"}]})
            return _FakeResp({})

        res = jarvis_sources.gather_sources("Estrategia", env=oauth_env, transport=fake_transport)
        self.assertEqual(res["active_sources"], ["Google Drive"])
        self.assertEqual(res["items"][0]["title"], "Estrategia.pdf")

    def test_orchestrator_runs_parallel_research_and_reports_honest_sources(self):
        def fake_sources(prompt, env=None, transport=None, system_instruction=None, max_output_tokens=4096, web_search=True):
            return {
                "text": "Hallazgos web",
                "sources": [{"title": "Fuente Web", "url": "https://example.com/web"}],
            }

        def fake_ask(prompt, env=None, transport=None, system_instruction=None, max_output_tokens=2048, web_search=False):
            if "Sintetiza" in prompt:
                return "Informe ejecutivo final."
            return "Análisis crítico de riesgos."

        def fake_cloud(query, env=None, transport=None):
            return {
                "items": [{"source": "Google Drive", "title": "Mercado.pdf", "url": "https://drive.google.com/1"}],
                "active_sources": ["Google Drive"],
                "unconfigured_sources": ["OneDrive", "Dropbox"],
                "errors": [],
            }

        def fake_transport(req, timeout=45):
            if "api.deepseek.com" in req.full_url:
                return _FakeResp({"choices": [{"message": {"content": "Análisis técnico DeepSeek."}}]})
            if "api.perplexity.ai" in req.full_url:
                return _FakeResp({
                    "choices": [{"message": {"content": "Investigación Perplexity."}}],
                    "citations": ["https://example.com/pplx"],
                })
            return _FakeResp({})

        out = jarvis_orchestrator.run_research(
            "Estudio de mercado",
            "Sistema",
            env={"GEMINI_API_KEY": "fake", "DEEPSEEK_API_KEY": "ds-fake", "PERPLEXITY_API_KEY": "px-fake",
                 "JARVIS_RESEARCH_VERIFIED_NO_COST": "gemini,gemini-search,cloud-sources,deepseek,perplexity"},
            transport=fake_transport,
            gemini_sources_fn=fake_sources,
            gemini_ask_fn=fake_ask,
            gather_sources_fn=fake_cloud,
        )
        self.assertIn("Informe ejecutivo final.", out["answer"])
        self.assertIn("Gemini + Google Search", out["answer"])
        self.assertIn("DeepSeek (deepseek-chat)", out["active_models"])
        self.assertIn("Perplexity (sonar)", out["active_models"])
        self.assertTrue(any(s.get("url") == "https://example.com/pplx" for s in out["web_sources"]))
        self.assertIn("Nubes consultadas: Google Drive.", out["answer"])
        self.assertIn("Nubes sin token en Cloud Run: OneDrive, Dropbox.", out["answer"])
        self.assertTrue(jarvis_sources.capabilities({"DEEPSEEK_API_KEY": "ds-fake"})["deepseek"])
        self.assertFalse(jarvis_sources.capabilities({})["deepseek"])
        self.assertTrue(jarvis_sources.capabilities({"PERPLEXITY_API_KEY": "px-fake"})["perplexity"])
        self.assertFalse(jarvis_sources.capabilities({})["perplexity"])

    def test_server_research_endpoint_returns_result(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = jarvis_server.JarvisApp(
                env={"JARVIS_ACCESS_TOKEN": "clave", "GEMINI_API_KEY": "fake"},
                state_file=root / "state.json",
                memory_file=root / "memory.json",
                research_fn=lambda p, s, env=None: {
                    "answer": f"Estudio completo para: {p}",
                    "active_models": ["Gemini + Google Search"],
                    "web_sources": [],
                    "cloud_sources": {},
                },
            )
            status, payload = app.handle_research({"prompt": "Analiza mercado salud"})
            self.assertEqual(status, 200)
            self.assertIn("Estudio completo para:", payload["result"]["answer"])
            self.assertEqual(payload["active_models"], ["Gemini + Google Search"])


if __name__ == "__main__":
    unittest.main()
