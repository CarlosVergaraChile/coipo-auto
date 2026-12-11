from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pmoa.scripts import jarvis_self_improve


class JarvisSelfImproveTest(unittest.TestCase):
    def test_blocks_out_of_scope_files_and_traversal(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "jarvis").mkdir()
            (root / "jarvis/app.js").write_text('"use strict";\n', encoding="utf-8")

            def bad_gemini(prompt, schema, env=None, system_instruction=None, max_output_tokens=8192):
                return {
                    "summary": "Intento fuera de alcance",
                    "files": [{"path": "HealthEye/prod.py", "content": "print(1)\n"}],
                }

            with self.assertRaises(ValueError):
                jarvis_self_improve.apply_improvement(root, "Editar HealthEye", ask_json_fn=bad_gemini)

            with self.assertRaises(ValueError):
                jarvis_self_improve.safe_target(root, ".github/workflows/main.yml")

    def test_applies_valid_scoped_improvement(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "jarvis").mkdir()
            (root / "jarvis/app.js").write_text('"use strict";\n', encoding="utf-8")

            def good_gemini(prompt, schema, env=None, system_instruction=None, max_output_tokens=8192):
                return {
                    "summary": "Agregar comentario de versión",
                    "files": [{"path": "jarvis/app.js", "content": '"use strict";\n// improved\n'}],
                }

            outcome = jarvis_self_improve.apply_improvement(
                root,
                "Agregar comentario en app.js",
                target_files=["jarvis/app.js"],
                ask_json_fn=good_gemini,
            )
            self.assertEqual(outcome["changed_files"], ["jarvis/app.js"])
            self.assertIn("// improved", (root / "jarvis/app.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
