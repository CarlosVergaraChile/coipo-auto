"""Tests for playbook/functional-capability-registry.json (#162 functional expansion)."""

import json
from pathlib import Path
import re
import unittest

REPO_ROOT = Path(__file__).resolve().parents[2]
REGISTRY_PATH = REPO_ROOT / "playbook" / "functional-capability-registry.json"

EXPECTED_DOMAIN_IDS = {
    "market_and_competitive_intelligence",
    "marketing_seo_ai_visibility",
    "product_and_system_design",
    "books_publications_editorial",
    "document_management_library",
    "quantitative_consulting_modeling",
    "web_maintenance_portfolio",
    "external_repo_inventory_reuse",
    "crm_social_capital",
    "quality_lean_and_finance_compliance",
}


class FunctionalCapabilityRegistryTests(unittest.TestCase):
    def test_schema_and_all_ten_domains_present(self):
        data = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        self.assertEqual(data.get("schema"), "coipo-functional-capability-registry-v1")
        self.assertEqual(data.get("issue"), 162)
        domains = data.get("domains", [])
        self.assertEqual(len(domains), 10)
        domain_ids = {d["id"] for d in domains}
        self.assertEqual(domain_ids, EXPECTED_DOMAIN_IDS)

        for domain in domains:
            self.assertTrue(domain.get("linked_issues"), f"{domain['id']} missing linked_issues")
            self.assertTrue(
                domain.get("existing_verified_assets"),
                f"{domain['id']} missing existing_verified_assets",
            )
            self.assertTrue(
                domain.get("dmaic_verification_gate"),
                f"{domain['id']} missing dmaic_verification_gate",
            )
            self.assertEqual(domain.get("cost_policy"), "zero_extra_cost")
            for candidate in domain.get("candidates_disabled_by_default", []):
                self.assertIs(
                    candidate.get("enabled"),
                    False,
                    f"Candidate {candidate.get('id')} must be disabled by default",
                )

    def test_no_private_emails_or_tokens_in_registry(self):
        raw = REGISTRY_PATH.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", raw))
        for token_prefix in ("ghp_", "gho_", "github_pat_", "AIza", "sk-"):
            self.assertNotIn(token_prefix, raw)


if __name__ == "__main__":
    unittest.main()
