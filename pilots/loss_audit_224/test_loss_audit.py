"""Unit & parity tests for COIPO #224 synthetic loss-audit pilot."""

from __future__ import annotations

import importlib.util
import re
import unittest

from pilots.loss_audit_224.audit_engine import RULE_NAMES, run_audit
from pilots.loss_audit_224.synthetic_data import generate_clean_dataset, generate_dataset

HAS_DUCKDB = importlib.util.find_spec("duckdb") is not None


class LossAuditPilot224Tests(unittest.TestCase):
    def test_seed_determinism_and_no_pii(self) -> None:
        ds1 = generate_dataset(seed=20261219)
        ds2 = generate_dataset(seed=20261219)
        self.assertEqual(ds1, ds2)
        # Ensure zero email addresses or Chilean RUT-like strings appear in synthetic entities
        serialized = repr(ds1)
        self.assertIsNone(re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", serialized))
        self.assertIsNone(re.search(r"\b\d{1,2}\.\d{3}\.\d{3}-[\dkK]\b", serialized))
        self.assertTrue(ds1["synthetic"])

    def test_negative_control_clean_dataset_zero_false_positives(self) -> None:
        clean = generate_clean_dataset(seed=20261219)
        for engine in (["sqlite", "duckdb"] if HAS_DUCKDB else ["sqlite"]):
            report = run_audit(clean, engine=engine)
            self.assertEqual(report["overall"]["total_findings"], 0, f"FP on clean dataset ({engine})")
            self.assertEqual(report["overall"]["fp"], 0)
            self.assertEqual(report["overall"]["false_positive_rate"], 0.0)
            for rule in RULE_NAMES:
                self.assertEqual(report["metrics_by_rule"][rule]["findings_count"], 0)

    def test_injected_anomalies_precision_recall_fpr_sqlite(self) -> None:
        ds = generate_dataset(seed=20261219)
        report = run_audit(ds, engine="sqlite")
        self.assertEqual(report["engine_used"], "sqlite")
        self._assert_quality_thresholds(report)

    @unittest.skipUnless(HAS_DUCKDB, "duckdb not installed in this Python interpreter")
    def test_injected_anomalies_duckdb_real_and_exact_parity(self) -> None:
        ds = generate_dataset(seed=20261219)
        r_duck = run_audit(ds, engine="duckdb")
        r_auto = run_audit(ds, engine="auto")
        r_sql = run_audit(ds, engine="sqlite")

        # Must actually execute DuckDB (no silent fallback)
        self.assertEqual(r_duck["engine_used"], "duckdb")
        self.assertEqual(r_auto["engine_used"], "duckdb")
        self.assertIsNotNone(r_duck["duckdb_version"])

        self._assert_quality_thresholds(r_duck)

        # Strict parity across DuckDB and SQLite3 on keys and CLP amounts per rule
        for rule in RULE_NAMES:
            duck_map = {row["finding_key"]: int(row["recoverable_clp"]) for row in r_duck["findings"][rule]}
            sql_map = {row["finding_key"]: int(row["recoverable_clp"]) for row in r_sql["findings"][rule]}
            self.assertEqual(duck_map, sql_map, f"Parity mismatch on {rule}")

        self.assertEqual(r_duck["overall"], r_sql["overall"])

    def _assert_quality_thresholds(self, report: dict) -> None:
        overall = report["overall"]
        self.assertGreaterEqual(overall["precision"], 0.95, report["metrics_by_rule"])
        self.assertGreaterEqual(overall["recall"], 0.95, report["metrics_by_rule"])
        self.assertLessEqual(overall["false_positive_rate"], 0.02, report["metrics_by_rule"])
        self.assertEqual(overall["detected_recoverable_clp"], overall["true_recoverable_clp"])
        for rule in RULE_NAMES:
            m = report["metrics_by_rule"][rule]
            self.assertGreater(m["expected_count"], 0)
            self.assertGreaterEqual(m["precision"], 0.95, f"{rule}: {m}")
            self.assertGreaterEqual(m["recall"], 0.95, f"{rule}: {m}")
            self.assertLessEqual(m["false_positive_rate"], 0.02, f"{rule}: {m}")
            self.assertEqual(m["detected_recoverable_clp"], m["true_recoverable_clp"], f"{rule}: {m}")


if __name__ == "__main__":
    unittest.main()
