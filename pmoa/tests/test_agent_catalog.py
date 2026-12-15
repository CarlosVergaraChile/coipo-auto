import unittest
from pmoa import agent_catalog

class AgentCatalogTest(unittest.TestCase):
    def test_backend_providers_include_deepseek(self):
        self.assertIn("deepseek", agent_catalog.BACKEND_PROVIDERS)
        self.assertIn("gemini", agent_catalog.BACKEND_PROVIDERS)

    def test_dispatch_agents_preserve_expected_sets(self):
        self.assertIn("auto", agent_catalog.MCP_DISPATCH_AGENTS)
        self.assertIn("mission_ops", agent_catalog.MCP_DISPATCH_AGENTS)
        self.assertNotIn("mission_ops", agent_catalog.TELEGRAM_AGENTS)
        self.assertIn("repo_readonly", agent_catalog.TELEGRAM_AGENTS)

    def test_coordination_includes_deepseek(self):
        self.assertIn("DeepSeek", agent_catalog.COORDINATION_AGENTS)
