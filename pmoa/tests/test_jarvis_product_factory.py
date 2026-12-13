"""Unit tests for pmoa.jarvis_product_factory."""

import json
from pathlib import Path
import tempfile
import unittest

from pmoa import jarvis_opportunities as opps
from pmoa import jarvis_product_factory as factory


class JarvisProductFactoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.repo_root = Path(__file__).resolve().parents[2]

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_and_verify_p1_product_package_with_offline_prototype(self):
        state_file = self.tmp_path / "opps.json"
        opps.run_opportunity_scan(self.repo_root, state_file=state_file, offline=True)
        store = opps.OpportunityStore(state_file)
        hec = store.get("opp-hec-healtheye-qxflow")
        self.assertIsNotNone(hec)

        out = factory.build_product_package(
            hec,
            self.tmp_path / "deliverables",
            enrich_fn=lambda opp: f"Nota local verificada para {opp['entity']}: priorizar REM-20 área quirúrgica.",
        )
        self.assertTrue(out["ok"])
        self.assertTrue(out["verification"]["ok"])
        self.assertEqual(out["verification"]["verified_files"], 4)

        pkg_dir = Path(out["package_dir"])
        brief = (pkg_dir / "opportunity-brief.md").read_text(encoding="utf-8")
        self.assertTrue(brief.startswith(factory.INTERNAL_DRAFT_BANNER))
        self.assertIn("Evidencia verificada real", brief)
        self.assertIn("Demo simulada offline", brief)
        self.assertIn("Hipótesis comerciales no aprobadas", brief)
        self.assertIn("Nota local verificada para Hospital El Carmen de Maipú", brief)

        blueprint = json.loads((pkg_dir / "product-blueprint.json").read_text(encoding="utf-8"))
        self.assertFalse(blueprint["data_intake_contract"]["pii_allowed"])
        self.assertFalse(blueprint["commercial_hypotheses_unapproved"]["approved"])

        proto = (pkg_dir / "prototype/index.html").read_text(encoding="utf-8")
        self.assertIn("Content-Security-Policy", proto)
        self.assertNotIn("localStorage", proto)
        self.assertNotIn("sessionStorage", proto)
        self.assertNotIn("https://", proto)

        # Tampering detection via SHA256SUMS.txt
        (pkg_dir / "opportunity-brief.md").write_text("tampered", encoding="utf-8")
        tamper_check = factory.verify_product_package(pkg_dir)
        self.assertFalse(tamper_check["ok"])
        self.assertTrue(any("sha256_mismatch" in e for e in tamper_check["errors"]))

    def test_refuses_excluded_entity_and_pii_enrichment(self):
        with self.assertRaises(ValueError):
            factory.build_product_package(
                {
                    "opportunity_id": "opp-mop",
                    "entity": "MOP",
                    "evidence_level": "verified_real",
                    "products": ["AquaEye"],
                },
                self.tmp_path / "deliverables",
            )

        with self.assertRaises(ValueError):
            factory.build_product_package(
                {
                    "opportunity_id": "opp-clean",
                    "title": "Hospital Clínico UChile",
                    "entity": "Hospital Clínico UChile",
                    "evidence_level": "verified_real",
                    "products": ["HealthEye"],
                },
                self.tmp_path / "deliverables",
                enrich_fn=lambda _o: "Contactar RUT 12.345.678-9",
            )


if __name__ == "__main__":
    unittest.main()
