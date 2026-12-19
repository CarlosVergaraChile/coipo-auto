"""Deterministic SQL loss-audit engine supporting DuckDB (MIT) and SQLite3 parity (#224).

All 5 audit rules execute as pure portable ANSI SQL queries — zero opaque ML.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any

from .synthetic_data import SPLIT_THRESHOLD_CLP, generate_dataset

RULE_NAMES = (
    "DUPLICATE_INVOICE",
    "SPLIT_ORDER_THRESHOLD",
    "PRICE_OUTLIER",
    "QTY_OVERBILLING",
    "EXPIRED_CONTRACT_BILLING",
)

# Portable ANSI SQL queries verified for identical semantics on DuckDB and SQLite3.
SQL_DUPLICATE_INVOICE = """
SELECT
    b.invoice_id AS finding_key,
    a.invoice_id AS original_invoice_id,
    b.supplier_id,
    b.sku_id,
    b.total_clp AS recoverable_clp,
    (b.invoice_day - a.invoice_day) AS days_apart
FROM invoices_receipts a
JOIN invoices_receipts b
  ON a.supplier_id = b.supplier_id
 AND a.sku_id = b.sku_id
 AND a.total_clp = b.total_clp
 AND a.invoice_id <> b.invoice_id
 AND (
       b.invoice_day > a.invoice_day
    OR (b.invoice_day = a.invoice_day AND b.invoice_id > a.invoice_id)
 )
 AND (b.invoice_day - a.invoice_day) <= 5
ORDER BY b.invoice_id
"""

SQL_SPLIT_ORDER_THRESHOLD = f"""
WITH under_threshold AS (
    SELECT po_id, supplier_id, sku_id, po_day, total_clp
    FROM purchase_orders
    WHERE total_clp < {int(SPLIT_THRESHOLD_CLP)}
),
cluster_starts AS (
    SELECT u.*
    FROM under_threshold u
    WHERE NOT EXISTS (
        SELECT 1
        FROM under_threshold prev
        WHERE prev.supplier_id = u.supplier_id
          AND prev.sku_id = u.sku_id
          AND (
                prev.po_day < u.po_day
             OR (prev.po_day = u.po_day AND prev.po_id < u.po_id)
          )
          AND (u.po_day - prev.po_day) <= 7
    )
),
grouped AS (
    SELECT
        a.supplier_id,
        a.sku_id,
        a.po_id AS anchor_po_id,
        a.po_day AS anchor_day,
        COUNT(b.po_id) AS po_count,
        SUM(b.total_clp) AS group_total_clp
    FROM cluster_starts a
    JOIN under_threshold b
      ON a.supplier_id = b.supplier_id
     AND a.sku_id = b.sku_id
     AND b.po_day >= a.po_day
     AND (b.po_day - a.po_day) <= 7
    GROUP BY a.supplier_id, a.sku_id, a.po_id, a.po_day
    HAVING COUNT(b.po_id) >= 3
       AND SUM(b.total_clp) > {int(SPLIT_THRESHOLD_CLP)}
)
SELECT
    supplier_id || '|' || sku_id || '|' || anchor_po_id AS finding_key,
    supplier_id,
    sku_id,
    anchor_day,
    po_count,
    group_total_clp AS recoverable_clp
FROM grouped
ORDER BY finding_key
"""

SQL_PRICE_OUTLIER = """
WITH loo_ranked AS (
    SELECT
        target.invoice_id AS target_id,
        peer.unit_price_clp AS peer_price,
        ROW_NUMBER() OVER (
            PARTITION BY target.invoice_id
            ORDER BY peer.unit_price_clp, peer.invoice_id
        ) AS rn,
        COUNT(*) OVER (PARTITION BY target.invoice_id) AS cnt
    FROM invoices_receipts target
    JOIN invoices_receipts peer
      ON peer.sku_id = target.sku_id
     AND peer.invoice_id <> target.invoice_id
),
medians AS (
    SELECT
        target_id,
        AVG(CAST(peer_price AS DOUBLE PRECISION)) AS median_price,
        MAX(cnt) AS sample_size
    FROM loo_ranked
    WHERE rn >= (cnt / 2.0) AND rn <= (cnt / 2.0 + 1)
    GROUP BY target_id
    HAVING MAX(cnt) >= 5
)
SELECT
    i.invoice_id AS finding_key,
    i.supplier_id,
    i.sku_id,
    i.unit_price_clp,
    ROUND(m.median_price, 2) AS median_baseline_price,
    i.qty_billed,
    CAST(ROUND((i.unit_price_clp - m.median_price) * i.qty_billed, 0) AS BIGINT) AS recoverable_clp
FROM invoices_receipts i
JOIN medians m ON i.invoice_id = m.target_id
WHERE i.unit_price_clp > m.median_price * 1.35
ORDER BY i.invoice_id
"""

SQL_QTY_OVERBILLING = """
SELECT
    invoice_id AS finding_key,
    supplier_id,
    sku_id,
    qty_billed,
    qty_received,
    (qty_billed - qty_received) AS qty_excess,
    CAST((qty_billed - qty_received) * unit_price_clp AS BIGINT) AS recoverable_clp
FROM invoices_receipts
WHERE qty_billed > qty_received
ORDER BY invoice_id
"""

SQL_EXPIRED_CONTRACT_BILLING = """
SELECT
    i.invoice_id AS finding_key,
    i.contract_id,
    i.supplier_id,
    i.sku_id,
    i.invoice_date,
    c.valid_to,
    i.unit_price_clp,
    c.agreed_unit_price_clp,
    CAST((i.unit_price_clp - c.agreed_unit_price_clp) * i.qty_billed AS BIGINT) AS recoverable_clp
FROM invoices_receipts i
JOIN contracts c ON i.contract_id = c.contract_id
WHERE i.invoice_day > c.valid_to_day
  AND i.unit_price_clp > c.agreed_unit_price_clp * 1.10
ORDER BY i.invoice_id
"""

RULE_QUERIES: dict[str, str] = {
    "DUPLICATE_INVOICE": SQL_DUPLICATE_INVOICE,
    "SPLIT_ORDER_THRESHOLD": SQL_SPLIT_ORDER_THRESHOLD,
    "PRICE_OUTLIER": SQL_PRICE_OUTLIER,
    "QTY_OVERBILLING": SQL_QTY_OVERBILLING,
    "EXPIRED_CONTRACT_BILLING": SQL_EXPIRED_CONTRACT_BILLING,
}

SCHEMA_DDL = """
CREATE TABLE contracts (
    contract_id VARCHAR,
    supplier_id VARCHAR,
    sku_id VARCHAR,
    agreed_unit_price_clp BIGINT,
    valid_from_day INTEGER,
    valid_to_day INTEGER,
    valid_from VARCHAR,
    valid_to VARCHAR
);
CREATE TABLE purchase_orders (
    po_id VARCHAR,
    supplier_id VARCHAR,
    sku_id VARCHAR,
    unit_id VARCHAR,
    po_day INTEGER,
    po_date VARCHAR,
    qty_ordered INTEGER,
    unit_price_clp BIGINT,
    total_clp BIGINT,
    contract_id VARCHAR
);
CREATE TABLE invoices_receipts (
    invoice_id VARCHAR,
    invoice_number VARCHAR,
    po_id VARCHAR,
    contract_id VARCHAR,
    supplier_id VARCHAR,
    sku_id VARCHAR,
    unit_id VARCHAR,
    invoice_day INTEGER,
    invoice_date VARCHAR,
    qty_billed INTEGER,
    qty_received INTEGER,
    unit_price_clp BIGINT,
    total_clp BIGINT
);
"""


def _try_import_duckdb():
    try:
        import duckdb  # type: ignore
        return duckdb
    except ImportError:
        return None


def _load_and_query_duckdb(dataset: dict[str, Any]) -> tuple[str, dict[str, list[dict[str, Any]]]]:
    duckdb = _try_import_duckdb()
    if duckdb is None:
        raise RuntimeError("duckdb package is not installed in this Python environment")
    con = duckdb.connect(database=":memory:")
    try:
        for stmt in SCHEMA_DDL.strip().split(";"):
            s = stmt.strip()
            if s:
                con.execute(s)
        _insert_rows(con, "contracts", dataset["contracts"])
        _insert_rows(con, "purchase_orders", dataset["purchase_orders"])
        _insert_rows(con, "invoices_receipts", dataset["invoices_receipts"])
        findings: dict[str, list[dict[str, Any]]] = {}
        for rule_name, sql in RULE_QUERIES.items():
            cur = con.execute(sql)
            cols = [desc[0] for desc in cur.description]
            findings[rule_name] = [dict(zip(cols, row)) for row in cur.fetchall()]
        return str(duckdb.__version__), findings
    finally:
        con.close()


def _load_and_query_sqlite(dataset: dict[str, Any]) -> tuple[str, dict[str, list[dict[str, Any]]]]:
    con = sqlite3.connect(":memory:")
    try:
        con.executescript(SCHEMA_DDL)
        _insert_rows(con, "contracts", dataset["contracts"])
        _insert_rows(con, "purchase_orders", dataset["purchase_orders"])
        _insert_rows(con, "invoices_receipts", dataset["invoices_receipts"])
        findings: dict[str, list[dict[str, Any]]] = {}
        for rule_name, sql in RULE_QUERIES.items():
            cur = con.execute(sql)
            cols = [desc[0] for desc in cur.description]
            findings[rule_name] = [dict(zip(cols, row)) for row in cur.fetchall()]
        return sqlite3.sqlite_version, findings
    finally:
        con.close()


def _insert_rows(con: Any, table: str, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    cols = list(rows[0].keys())
    placeholders = ", ".join(["?"] * len(cols))
    col_sql = ", ".join(cols)
    sql = f"INSERT INTO {table} ({col_sql}) VALUES ({placeholders})"
    values = [tuple(r[c] for c in cols) for r in rows]
    con.executemany(sql, values)


def _compute_metrics(
    findings: dict[str, list[dict[str, Any]]],
    ground_truth: dict[str, dict[str, int]],
    total_universe_by_rule: dict[str, int],
) -> tuple[dict[str, Any], dict[str, Any]]:
    per_rule: dict[str, Any] = {}
    tot_tp = tot_fp = tot_fn = tot_tn = 0
    tot_det_clp = tot_true_clp = 0

    for rule in RULE_NAMES:
        pred_map = {row["finding_key"]: int(row["recoverable_clp"]) for row in findings[rule]}
        gt_map = ground_truth.get(rule, {})
        pred_keys = set(pred_map.keys())
        gt_keys = set(gt_map.keys())

        tp = len(pred_keys & gt_keys)
        fp = len(pred_keys - gt_keys)
        fn = len(gt_keys - pred_keys)
        universe = max(total_universe_by_rule[rule], tp + fp + fn)
        tn = max(0, universe - (tp + fp + fn))

        precision = tp / (tp + fp) if (tp + fp) > 0 else (1.0 if fn == 0 else 0.0)
        recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0

        det_clp = sum(pred_map.values())
        true_clp = sum(gt_map.values())

        per_rule[rule] = {
            "findings_count": len(pred_keys),
            "expected_count": len(gt_keys),
            "tp": tp,
            "fp": fp,
            "fn": fn,
            "tn": tn,
            "precision": round(precision, 6),
            "recall": round(recall, 6),
            "f1": round(f1, 6),
            "false_positive_rate": round(fpr, 6),
            "detected_recoverable_clp": det_clp,
            "true_recoverable_clp": true_clp,
        }
        tot_tp += tp
        tot_fp += fp
        tot_fn += fn
        tot_tn += tn
        tot_det_clp += det_clp
        tot_true_clp += true_clp

    g_prec = tot_tp / (tot_tp + tot_fp) if (tot_tp + tot_fp) > 0 else (1.0 if tot_fn == 0 else 0.0)
    g_rec = tot_tp / (tot_tp + tot_fn) if (tot_tp + tot_fn) > 0 else 1.0
    g_f1 = (2 * g_prec * g_rec / (g_prec + g_rec)) if (g_prec + g_rec) > 0 else 0.0
    g_fpr = tot_fp / (tot_fp + tot_tn) if (tot_fp + tot_tn) > 0 else 0.0

    overall = {
        "total_findings": tot_tp + tot_fp,
        "total_expected": tot_tp + tot_fn,
        "tp": tot_tp,
        "fp": tot_fp,
        "fn": tot_fn,
        "tn": tot_tn,
        "precision": round(g_prec, 6),
        "recall": round(g_rec, 6),
        "f1": round(g_f1, 6),
        "false_positive_rate": round(g_fpr, 6),
        "detected_recoverable_clp": tot_det_clp,
        "true_recoverable_clp": tot_true_clp,
    }
    return per_rule, overall


def run_audit(dataset: dict[str, Any], engine: str = "auto") -> dict[str, Any]:
    """Run all 5 deterministic SQL audit rules on the provided dataset."""
    if engine not in ("auto", "duckdb", "sqlite"):
        raise ValueError(f"Unsupported engine: {engine}")

    if engine == "duckdb":
        version, findings = _load_and_query_duckdb(dataset)
        engine_used = "duckdb"
        duckdb_version: str | None = version
    elif engine == "sqlite":
        version, findings = _load_and_query_sqlite(dataset)
        engine_used = "sqlite"
        duckdb_version = None
    else:
        if _try_import_duckdb() is not None:
            version, findings = _load_and_query_duckdb(dataset)
            engine_used = "duckdb"
            duckdb_version = version
        else:
            version, findings = _load_and_query_sqlite(dataset)
            engine_used = "sqlite"
            duckdb_version = None

    universe = {
        "DUPLICATE_INVOICE": len(dataset["invoices_receipts"]),
        "SPLIT_ORDER_THRESHOLD": len(dataset["purchase_orders"]),
        "PRICE_OUTLIER": len(dataset["invoices_receipts"]),
        "QTY_OVERBILLING": len(dataset["invoices_receipts"]),
        "EXPIRED_CONTRACT_BILLING": len(dataset["invoices_receipts"]),
    }
    per_rule, overall = _compute_metrics(findings, dataset.get("ground_truth", {}), universe)

    payload: dict[str, Any] = {
        "pilot": "COIPO-224-LOSS-AUDIT",
        "synthetic": bool(dataset.get("synthetic", True)),
        "seed": dataset.get("seed"),
        "engine_used": engine_used,
        "engine_version": version,
        "duckdb_version": duckdb_version,
        "row_counts": {
            "contracts": len(dataset["contracts"]),
            "purchase_orders": len(dataset["purchase_orders"]),
            "invoices_receipts": len(dataset["invoices_receipts"]),
        },
        "metrics_by_rule": per_rule,
        "overall": overall,
        "findings": findings,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    payload["manifest_sha256"] = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="COIPO #224 synthetic SQL loss-audit pilot")
    parser.add_argument("--engine", choices=("auto", "duckdb", "sqlite"), default="auto")
    parser.add_argument("--seed", type=int, default=20261219)
    parser.add_argument("--out", type=Path, default=None, help="Optional JSON report path")
    parser.add_argument("--include-findings", action="store_true", help="Keep full finding rows in JSON output")
    args = parser.parse_args(argv)

    dataset = generate_dataset(seed=args.seed)
    report = run_audit(dataset, engine=args.engine)
    if not args.include_findings:
        summary_report = dict(report)
        summary_report["findings_sample_keys"] = {
            k: [r["finding_key"] for r in v[:5]] for k, v in report["findings"].items()
        }
        del summary_report["findings"]
        output_obj = summary_report
    else:
        output_obj = report

    text = json.dumps(output_obj, indent=2, ensure_ascii=False)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
