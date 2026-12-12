"""Deterministic checks for COIPO archive guideline and #150 evidence."""

import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


class ArchiveGuidelineTests(unittest.TestCase):
    def test_guideline_and_deliverable_naming_and_privacy(self):
        guideline = (ROOT / "docs" / "COIPO-archive-guideline.md").read_text(encoding="utf-8")
        self.assertIn("153n0_D9FaVwqAczYdiCEXCsuL3nJKjr2", guideline)
        self.assertIn("1lLzq-HZYceZW9SlCjMLsu8rJPkChHXNB", guideline)
        self.assertIn("AAAA-MM-DD_producto_agente_version", guideline)

        deliverable = ROOT / "pmoa" / "evidence" / "issue-150" / "2026-12-12_coipo_antigravity_v1.md"
        self.assertTrue(deliverable.exists())
        self.assertRegex(deliverable.stem, r"^\d{4}-\d{2}-\d{2}_[a-z0-9]+_[a-z0-9]+_v\d+$")

    def test_transmission_log_schema(self):
        log_path = ROOT / "pmoa" / "evidence" / "issue-150" / "transmission-log.json"
        data = json.loads(log_path.read_text(encoding="utf-8"))
        self.assertEqual(data["issue"], 150)
        self.assertEqual(data["request_id"], "coipo-archivo-20261212-antigravity")
        agents = {item["agent"]: item["status"] for item in data["transmissions"]}
        self.assertEqual(agents["antigravity"], "confirmed")
        self.assertEqual(agents["gemini"], "confirmed")
        self.assertIn("deepseek", agents)
        self.assertIn("meta_ai", agents)
        self.assertIn("codex", agents)


if __name__ == "__main__":
    unittest.main()
