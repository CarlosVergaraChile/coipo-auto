"""Unit tests for pmoa.jarvis_opportunities."""

import io
import json
from pathlib import Path
import tempfile
import unittest

from pmoa import jarvis_opportunities as opps


class FakeCkanOpener:
    def __init__(self, *, fail=False):
        self.fail = fail
        self.urls = []

    def open(self, req, timeout=10.0):
        del timeout
        self.urls.append(req.full_url)
        if self.fail:
            raise OSError("network_unreachable")
        body = {
            "success": True,
            "result": {
                "title": "REM20 Live Mock",
                "metadata_modified": "2026-12-12T10:00:00Z",
                "resources": [
                    {"last_modified": "2026-12-12T15:00:00Z"},
                ],
            },
        }
        return io.BytesIO(json.dumps(body).encode("utf-8"))


class JarvisOpportunitiesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self.tmp.name)
        self.repo_root = Path(__file__).resolve().parents[2]

    def tearDown(self):
        self.tmp.cleanup()

    def test_policy_excludes_mop_carlos_solar_and_pii(self):
        cases = [
            {
                "opportunity_id": "opp-mop-test",
                "title": "Licitación MOP Concesiones",
                "entity": "Ministerio de Obras Públicas",
                "evidence_level": "verified_real",
                "products": ["AquaEye"],
            },
            {
                "opportunity_id": "opp-solar-test",
                "title": "Proyecto Carlos Solar",
                "entity": "Carlos Solar",
                "evidence_level": "verified_real",
                "products": ["HealthEye"],
            },
            {
                "opportunity_id": "opp-rut-test",
                "title": "Paciente RUT 12.345.678-9",
                "entity": "Hospital Demo",
                "evidence_level": "verified_real",
                "products": ["HealthEye"],
            },
            {
                "opportunity_id": "opp-email-test",
                "title": "Contacto personal",
                "entity": "Hospital Demo",
                "summary": "Escribir a persona@gmail.com",
                "evidence_level": "verified_real",
                "products": ["QxFlow"],
            },
        ]
        for item in cases:
            ok, reasons = opps.validate_opportunity_policy(item)
            self.assertFalse(ok, msg=f"Expected rejection for {item}")
            self.assertTrue(reasons)
            self.assertEqual(opps.score_opportunity(item)["total"], 0)

    def test_portfolio_scan_scores_hec_highest_and_merges_ckan(self):
        state_file = self.tmp_path / "opps.json"
        fake_opener = FakeCkanOpener()
        res = opps.run_opportunity_scan(
            self.repo_root,
            state_file=state_file,
            offline=False,
            opener=fake_opener,
        )
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(res["summary"]["ckan_endpoints_probed"], 1)
        self.assertEqual(res["summary"]["ckan_endpoints_reachable"], res["summary"]["ckan_endpoints_probed"])
        self.assertTrue(state_file.is_file())

        store = opps.OpportunityStore(state_file)
        ranked = store.list_opportunities()
        self.assertTrue(ranked)
        ids = [o["opportunity_id"] for o in ranked]
        self.assertIn("opp-hec-healtheye-qxflow", ids)
        hec = store.get("opp-hec-healtheye-qxflow")
        self.assertEqual(hec["priority_tier"], "priority_1")
        self.assertEqual(hec["deis_code"], "111101")
        self.assertGreaterEqual(hec["score"]["total"], 85)

    def test_ckan_failure_degrades_gracefully_and_lifecycle_is_preserved(self):
        state_file = self.tmp_path / "opps.json"
        opps.run_opportunity_scan(
            self.repo_root,
            state_file=state_file,
            offline=True,
        )
        store = opps.OpportunityStore(state_file)
        store.mark_status("opp-hec-healtheye-qxflow", "product_drafted", {"deliverable_sha256": "abc123"})

        res2 = opps.run_opportunity_scan(
            self.repo_root,
            state_file=state_file,
            offline=False,
            opener=FakeCkanOpener(fail=True),
        )
        self.assertTrue(res2["ok"])
        self.assertEqual(res2["summary"]["ckan_endpoints_reachable"], 0)
        hec = store.get("opp-hec-healtheye-qxflow")
        self.assertEqual(hec["status"], "product_drafted")
        self.assertEqual(hec["deliverable_sha256"], "abc123")

    def test_register_external_signal_respects_policy_and_excludes_violations(self):
        state_file = self.tmp_path / "opps.json"
        store = opps.OpportunityStore(state_file)
        good = opps.register_external_signal(
            store,
            title="Piloto Trazabilidad Pabellones",
            entity="Servicio Salud Metropolitano Sur",
            products=["QxFlow"],
            source_url="https://datos.gob.cl/dataset/ejemplo",
            evidence_level="verified_real",
            priority_tier="priority_1",
        )
        self.assertTrue(good["policy_ok"])
        self.assertEqual(good["status"], "qualified")

        bad = opps.register_external_signal(
            store,
            title="Licitación Vial MOP",
            entity="MOP",
            products=["Concesiones"],
            source_url="https://example.cl",
            evidence_level="unapproved_hypothesis",
        )
        self.assertFalse(bad["policy_ok"])
        self.assertEqual(bad["status"], "excluded_by_policy")
        visible_ids = [o["opportunity_id"] for o in store.list_opportunities()]
        self.assertNotIn(bad["opportunity_id"], visible_ids)


if __name__ == "__main__":
    unittest.main()
