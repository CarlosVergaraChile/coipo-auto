import unittest
from pathlib import Path
from pmoa import jarvis_server


class JarvisConstitutionTest(unittest.TestCase):
    def test_agents_md_has_new_sections(self):
        text = (Path(__file__).resolve().parents[2] / "AGENTS.md").read_text(encoding="utf-8")
        self.assertIn("Proteccion del dueno, coach y autonomia", text)
        self.assertIn("Investigacion previa", text)
        self.assertIn("Autonomia conversacional", text)
        self.assertIn("Aprendizaje y automejora", text)

    def test_system_instruction_includes_owner_profile(self):
        instr = jarvis_server.build_system_instruction(
            {"permanent_rules": [], "facts": []},
            {"decisions": [], "work_items": []},
        )
        self.assertIn("Perfil aprobado del dueno", instr)
        self.assertIn("Rasgos:", instr)

    def test_system_instruction_includes_investigation_rules(self):
        instr = jarvis_server.build_system_instruction(
            {"permanent_rules": [], "facts": []},
            {"decisions": [], "work_items": []},
        )
        self.assertIn("investigacion previa", instr.lower())
        self.assertIn("infactibilidad", instr.lower())

    def test_defaults_exist(self):
        self.assertTrue(jarvis_server.DEFAULT_OWNER_PROFILE["traits"])
        self.assertTrue(len(jarvis_server.DEFAULT_INVESTIGATION_RULES) >= 3)


if __name__ == "__main__":
    unittest.main()
