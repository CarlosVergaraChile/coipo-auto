import unittest
from pmoa import jarvis_orchestrator

class GroqTest(unittest.TestCase):
    def test_call_groq_without_key_returns_none(self):
        self.assertIsNone(jarvis_orchestrator._call_groq("ping", "sys", {"GROQ_API_KEY": ""}))

    def test_ask_groq_returns_none_without_key(self):
        self.assertIsNone(jarvis_orchestrator.ask_groq("ping", "sys", env={}))
