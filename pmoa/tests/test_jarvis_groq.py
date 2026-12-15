import unittest
from pmoa import jarvis_orchestrator

class GroqTest(unittest.TestCase):
    def test_call_groq_without_key_returns_none(self):
        self.assertIsNone(jarvis_orchestrator._call_groq("ping", "sys", {"GROQ_API_KEY": ""}))

    def test_ask_groq_returns_none_without_key(self):
        self.assertIsNone(jarvis_orchestrator.ask_groq("ping", "sys", env={}))


class OrchestraToolsTest(unittest.TestCase):
    def test_capabilities_include_orchestra_tools(self):
        from pmoa import jarvis_sources
        caps = jarvis_sources.capabilities({"GROQ_API_KEY": "g", "N8N_WEBHOOK_URL": "https://n8n.example/hook"})
        self.assertTrue(caps["groq"])
        self.assertTrue(caps["n8n"])
        self.assertFalse(caps["hubspot"])
        self.assertFalse(caps["zapier"])

    def test_n8n_webhook_requires_https(self):
        from pmoa import jarvis_sources
        with self.assertRaises(ValueError):
            jarvis_sources.trigger_n8n_webhook("ping", {}, env={"N8N_WEBHOOK_URL": "http://insecure.local/hook"})

