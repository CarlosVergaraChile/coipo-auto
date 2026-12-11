import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pmoa.scripts import gemini_executor as gemini


class GeminiExecutorTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.env = {"PMOA_GEMINI_FREE_TIER_KEY": "test-key", "PMOA_GEMINI_BILLING_DISABLED": "true"}

    def response(self, files):
        return {"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": json.dumps({"files": files})},
        ]}}]}

    def test_rejects_unknown_cost_and_out_of_scope_file(self):
        with patch.object(gemini, "api_json") as request:
            with self.assertRaisesRegex(ValueError, "free_tier_not_configured"):
                gemini.apply_gemini(self.root, "build", 53, {"index.html"}, {})
            request.assert_not_called()
            request.return_value = self.response([
                {"path": "index.html", "content": "authorized"},
                {"path": "other.html", "content": "out of scope"},
            ])
            with self.assertRaisesRegex(ValueError, "unapproved_output"):
                gemini.apply_gemini(self.root, "build", 53, {"index.html"}, self.env)
            self.assertEqual(list(self.root.iterdir()), [])

    def test_public_jarvis_preset_does_not_send_private_scope_or_files(self):
        (self.root / "jarvis").mkdir()
        (self.root / "jarvis/index.html").write_text("PRIVATE_FILE_CONTENT")
        files = [
            {"path": "jarvis/index.html", "content": (
                '<a href="PMOA_CHAT_URL">ChatGPT</a> <a href="PMOA_PROJECT_URL">PMOA</a>'
            )},
            {"path": "jarvis/app.js", "content": '"use strict";\n'},
            {"path": "jarvis/styles.css", "content": "body { margin: 0; }\n"},
        ]
        with patch.object(gemini, "api_json", return_value=self.response(files)) as request:
            result = gemini.apply_gemini(
                self.root, "PRIVATE_ISSUE_CONTENT", 53, gemini.JARVIS_FILES, self.env,
                public_jarvis_brief=True,
            )
        sent = json.dumps(request.call_args.kwargs["body"])
        self.assertNotIn("PRIVATE_", sent)
        self.assertNotIn("github.com", sent)
        self.assertNotIn("test-key", sent)
        self.assertEqual(result, "gemini-2.5-flash")
        html = (self.root / "jarvis/index.html").read_text()
        self.assertIn('href="https://chatgpt.com/"', html)
        self.assertIn('href="https://github.com/', html)


if __name__ == "__main__":
    unittest.main()
