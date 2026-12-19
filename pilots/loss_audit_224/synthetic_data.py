"""Deterministic synthetic dataset generator for procurement/billing loss auditing (#224).

100% fictitious entities (PROV-xxx, SKU-xxx, UNID-xx). Zero PII, zero real RUTs or clients.
"""

from __future__ import annotations

import datetime as dt
import random
from typing import Any

EPOCH = dt.date(2026, 1, 1)
UTM_CLP_DEC_2026 = 72_802
SPLIT_THRESHOLD_UTM = 100
SPLIT_THRESHOLD_CLP = UTM_CLP_DEC_2026 * SPLIT_THRESHOLD_UTM  # 7,280,200 CLP

SUPPLIERS = [f"PROV-{i:03d}" for i in range(1, 26)]
UNITS = [f"UNID-{i:02d}" for i in range(1, 7)]
SKUS = [f"SKU-{i:03d}" for i in range(1, 41)]


def _iso_from_day(day: int) -> str:
    return (EPOCH + dt.timedelta(days=day)).isoformat()


def _base_prices(rng: random.Random) -> dict[str, int]:
    # Round to hundreds of CLP for deterministic clarity
    return {sku: rng.randrange(15_000, 180_000, 500) for sku in SKUS}


def _build_base_dataset(seed: int, *, include_anomalies: bool) -> dict[str, Any]:
    rng = random.Random(seed)
    base_price = _base_prices(rng)

    # Contracts: active all year (days 0..364) for SKU-001..SKU-030,
    # expired early (day 180) for SKU-031..SKU-040 so expired-contract checks stay isolated.
    contracts: list[dict[str, Any]] = []
    contract_by_sku: dict[str, dict[str, Any]] = {}
    for idx, sku in enumerate(SKUS, start=1):
        supplier_id = SUPPLIERS[(idx - 1) % len(SUPPLIERS)]
        valid_to_day = 180 if idx >= 31 else 364
        c = {
            "contract_id": f"CTR-{idx:03d}",
            "supplier_id": supplier_id,
            "sku_id": sku,
            "agreed_unit_price_clp": base_price[sku],
            "valid_from_day": 0,
            "valid_to_day": valid_to_day,
            "valid_from": _iso_from_day(0),
            "valid_to": _iso_from_day(valid_to_day),
        }
        contracts.append(c)
        contract_by_sku[sku] = c

    purchase_orders: list[dict[str, Any]] = []
    invoices_receipts: list[dict[str, Any]] = []

    po_seq = 1
    inv_seq = 1

    # Generate 24 clean PO + invoice/receipt records per SKU-001..SKU-030 (720 rows),
    # spaced by 14 days so no accidental duplicate invoices or split orders ever arise.
    # Keep unit prices within +/- 6% of baseline and total CLP well below 100 UTM (except clean variety).
    for sku_idx in range(1, 31):
        sku = f"SKU-{sku_idx:03d}"
        c = contract_by_sku[sku]
        supplier_id = c["supplier_id"]
        bp = c["agreed_unit_price_clp"]
        for k in range(24):
            day = 5 + k * 14
            if day > 340:
                continue
            unit_id = UNITS[(sku_idx + k) % len(UNITS)]
            # Deterministic small variation +/- 5%
            factor = 0.95 + ((sku_idx * 7 + k * 3) % 11) * 0.01
            unit_price = int(round(bp * factor / 10.0) * 10)
            # Keep clean PO totals distinct by varying qty deterministically and comfortably < 60 UTM
            max_qty = max(2, int((SPLIT_THRESHOLD_CLP * 0.55) // unit_price))
            qty = min(max_qty, 4 + ((sku_idx + k * 2) % 12))
            total_clp = qty * unit_price

            po_id = f"PO-{po_seq:05d}"
            inv_id = f"INV-{inv_seq:05d}"
            po_seq += 1
            inv_seq += 1

            purchase_orders.append(
                {
                    "po_id": po_id,
                    "supplier_id": supplier_id,
                    "sku_id": sku,
                    "unit_id": unit_id,
                    "po_day": day,
                    "po_date": _iso_from_day(day),
                    "qty_ordered": qty,
                    "unit_price_clp": unit_price,
                    "total_clp": total_clp,
                    "contract_id": c["contract_id"],
                }
            )
            invoices_receipts.append(
                {
                    "invoice_id": inv_id,
                    "invoice_number": f"FAC-{inv_seq - 1:06d}",
                    "po_id": po_id,
                    "contract_id": c["contract_id"],
                    "supplier_id": supplier_id,
                    "sku_id": sku,
                    "unit_id": unit_id,
                    "invoice_day": day + 1,
                    "invoice_date": _iso_from_day(day + 1),
                    "qty_billed": qty,
                    "qty_received": qty,
                    "unit_price_clp": unit_price,
                    "total_clp": total_clp,
                }
            )

    # Also generate clean in-contract history for SKU-031..SKU-040 (days 10..150, spaced by 15 days)
    for sku_idx in range(31, 41):
        sku = f"SKU-{sku_idx:03d}"
        c = contract_by_sku[sku]
        supplier_id = c["supplier_id"]
        bp = c["agreed_unit_price_clp"]
        for k in range(10):
            day = 10 + k * 15
            unit_id = UNITS[(sku_idx + k) % len(UNITS)]
            unit_price = bp
            max_qty = max(2, int((SPLIT_THRESHOLD_CLP * 0.45) // unit_price))
            qty = min(max_qty, 3 + (k % 8))
            total_clp = qty * unit_price
            po_id = f"PO-{po_seq:05d}"
            inv_id = f"INV-{inv_seq:05d}"
            po_seq += 1
            inv_seq += 1
            purchase_orders.append(
                {
                    "po_id": po_id,
                    "supplier_id": supplier_id,
                    "sku_id": sku,
                    "unit_id": unit_id,
                    "po_day": day,
                    "po_date": _iso_from_day(day),
                    "qty_ordered": qty,
                    "unit_price_clp": unit_price,
                    "total_clp": total_clp,
                    "contract_id": c["contract_id"],
                }
            )
            invoices_receipts.append(
                {
                    "invoice_id": inv_id,
                    "invoice_number": f"FAC-{inv_seq - 1:06d}",
                    "po_id": po_id,
                    "contract_id": c["contract_id"],
                    "supplier_id": supplier_id,
                    "sku_id": sku,
                    "unit_id": unit_id,
                    "invoice_day": day + 1,
                    "invoice_date": _iso_from_day(day + 1),
                    "qty_billed": qty,
                    "qty_received": qty,
                    "unit_price_clp": unit_price,
                    "total_clp": total_clp,
                }
            )

    ground_truth: dict[str, dict[str, int]] = {
        "DUPLICATE_INVOICE": {},
        "SPLIT_ORDER_THRESHOLD": {},
        "PRICE_OUTLIER": {},
        "QTY_OVERBILLING": {},
        "EXPIRED_CONTRACT_BILLING": {},
    }

    if include_anomalies:
        # 1) DUPLICATE_INVOICE (10 cases): pick 10 clean invoices from SKU-001..SKU-010,
        # re-bill exact same (supplier_id, sku_id, total_clp) 2 days later with new invoice_id.
        clean_by_sku: dict[str, dict[str, Any]] = {}
        for row in invoices_receipts:
            clean_by_sku.setdefault(row["sku_id"], row)

        for idx in range(1, 11):
            sku = f"SKU-{idx:03d}"
            orig = clean_by_sku[sku]
            dup_inv_id = f"INV-DUP-{idx:03d}"
            dup_day = orig["invoice_day"] + 2
            invoices_receipts.append(
                {
                    "invoice_id": dup_inv_id,
                    "invoice_number": f"FAC-DUP-{idx:03d}",
                    "po_id": orig["po_id"],
                    "contract_id": orig["contract_id"],
                    "supplier_id": orig["supplier_id"],
                    "sku_id": orig["sku_id"],
                    "unit_id": orig["unit_id"],
                    "invoice_day": dup_day,
                    "invoice_date": _iso_from_day(dup_day),
                    "qty_billed": orig["qty_billed"],
                    "qty_received": orig["qty_received"],
                    "unit_price_clp": orig["unit_price_clp"],
                    "total_clp": orig["total_clp"],
                }
            )
            ground_truth["DUPLICATE_INVOICE"][dup_inv_id] = int(orig["total_clp"])

        # 2) SPLIT_ORDER_THRESHOLD (8 groups x 3 POs = 24 POs): SKU-011..SKU-018,
        # each PO < 100 UTM (~45 UTM), 3 POs within 4 days summing ~135 UTM > 100 UTM.
        # Keep prices at exact baseline (no price outlier) and no invoices > duplicate threshold.
        for g_idx, sku_idx in enumerate(range(11, 19), start=1):
            sku = f"SKU-{sku_idx:03d}"
            c = contract_by_sku[sku]
            supplier_id = c["supplier_id"]
            bp = c["agreed_unit_price_clp"]
            # Choose unit_price = bp and qty so single PO is ~45 UTM (strictly < 100 UTM)
            qty = max(2, int((SPLIT_THRESHOLD_CLP * 0.45) // bp))
            # Guard against degenerate case where qty*3*bp <= threshold
            while qty * bp * 3 <= SPLIT_THRESHOLD_CLP:
                qty += 1
            assert qty * bp < SPLIT_THRESHOLD_CLP
            # Place year-end split burst at day 354 (27 days after last clean PO on day 327)
            # so clusters never collide with routine 14-day replenishment POs.
            group_start_day = 354
            group_total = 0
            for offset in (0, 2, 4):
                po_id = f"PO-SPL-{g_idx:02d}-{offset}"
                # Slight qty variance NOT used here so total stays cleanly under 100 UTM per PO
                po_total = qty * bp
                group_total += po_total
                purchase_orders.append(
                    {
                        "po_id": po_id,
                        "supplier_id": supplier_id,
                        "sku_id": sku,
                        "unit_id": UNITS[g_idx % len(UNITS)],
                        "po_day": group_start_day + offset,
                        "po_date": _iso_from_day(group_start_day + offset),
                        "qty_ordered": qty,
                        "unit_price_clp": bp,
                        "total_clp": po_total,
                        "contract_id": c["contract_id"],
                    }
                )
            # Key by deterministic split group identifier: supplier_id|sku_id|window_anchor
            group_key = f"{supplier_id}|{sku}|PO-SPL-{g_idx:02d}-0"
            ground_truth["SPLIT_ORDER_THRESHOLD"][group_key] = int(group_total)

        # 3) PRICE_OUTLIER (12 cases): SKU-019..SKU-030 (already have 24 clean invoices each).
        # Bill at 1.55x baseline price (well above 1.35x median), spaced safely from clean days.
        for o_idx, sku_idx in enumerate(range(19, 31), start=1):
            sku = f"SKU-{sku_idx:03d}"
            c = contract_by_sku[sku]
            supplier_id = c["supplier_id"]
            bp = c["agreed_unit_price_clp"]
            # Compute actual clean median for this SKU so expected recoverable matches SQL exact formula
            sku_prices = sorted(
                r["unit_price_clp"] for r in invoices_receipts if r["sku_id"] == sku
            )
            mid = len(sku_prices) // 2
            med = (
                sku_prices[mid]
                if len(sku_prices) % 2 == 1
                else (sku_prices[mid - 1] + sku_prices[mid]) / 2.0
            )
            outlier_price = int(round(bp * 1.55 / 10.0) * 10)
            qty = 5 + (o_idx % 4)
            total_clp = qty * outlier_price
            day = 348
            po_id = f"PO-PRC-{o_idx:03d}"
            inv_id = f"INV-PRC-{o_idx:03d}"
            purchase_orders.append(
                {
                    "po_id": po_id,
                    "supplier_id": supplier_id,
                    "sku_id": sku,
                    "unit_id": UNITS[o_idx % len(UNITS)],
                    "po_day": day,
                    "po_date": _iso_from_day(day),
                    "qty_ordered": qty,
                    "unit_price_clp": outlier_price,
                    "total_clp": total_clp,
                    "contract_id": c["contract_id"],
                }
            )
            invoices_receipts.append(
                {
                    "invoice_id": inv_id,
                    "invoice_number": f"FAC-PRC-{o_idx:03d}",
                    "po_id": po_id,
                    "contract_id": c["contract_id"],
                    "supplier_id": supplier_id,
                    "sku_id": sku,
                    "unit_id": UNITS[o_idx % len(UNITS)],
                    "invoice_day": day + 1,
                    "invoice_date": _iso_from_day(day + 1),
                    "qty_billed": qty,
                    "qty_received": qty,
                    "unit_price_clp": outlier_price,
                    "total_clp": total_clp,
                }
            )
            ground_truth["PRICE_OUTLIER"][inv_id] = int(round((outlier_price - med) * qty))

        # 4) QTY_OVERBILLING (10 cases): SKU-001..SKU-010 on day 352 (away from clean/duplicates),
        # normal unit price, qty_billed > qty_received by 6..15 units.
        for q_idx, sku_idx in enumerate(range(1, 11), start=1):
            sku = f"SKU-{sku_idx:03d}"
            c = contract_by_sku[sku]
            supplier_id = c["supplier_id"]
            bp = c["agreed_unit_price_clp"]
            qty_received = 10 + q_idx
            extra = 5 + q_idx
            qty_billed = qty_received + extra
            total_clp = qty_billed * bp
            day = 352
            po_id = f"PO-QTY-{q_idx:03d}"
            inv_id = f"INV-QTY-{q_idx:03d}"
            purchase_orders.append(
                {
                    "po_id": po_id,
                    "supplier_id": supplier_id,
                    "sku_id": sku,
                    "unit_id": UNITS[q_idx % len(UNITS)],
                    "po_day": day,
                    "po_date": _iso_from_day(day),
                    "qty_ordered": qty_received,
                    "unit_price_clp": bp,
                    "total_clp": qty_received * bp,
                    "contract_id": c["contract_id"],
                }
            )
            invoices_receipts.append(
                {
                    "invoice_id": inv_id,
                    "invoice_number": f"FAC-QTY-{q_idx:03d}",
                    "po_id": po_id,
                    "contract_id": c["contract_id"],
                    "supplier_id": supplier_id,
                    "sku_id": sku,
                    "unit_id": UNITS[q_idx % len(UNITS)],
                    "invoice_day": day + 1,
                    "invoice_date": _iso_from_day(day + 1),
                    "qty_billed": qty_billed,
                    "qty_received": qty_received,
                    "unit_price_clp": bp,
                    "total_clp": total_clp,
                }
            )
            ground_truth["QTY_OVERBILLING"][inv_id] = int(extra * bp)

        # 5) EXPIRED_CONTRACT_BILLING (10 cases): SKU-031..SKU-040 (contracts expired day 180).
        # Billed on day 210..255 at 1.20x agreed price (>10% surcharge, <1.35x so no PRICE_OUTLIER overlap).
        for e_idx, sku_idx in enumerate(range(31, 41), start=1):
            sku = f"SKU-{sku_idx:03d}"
            c = contract_by_sku[sku]
            supplier_id = c["supplier_id"]
            bp = c["agreed_unit_price_clp"]
            billed_price = int(round(bp * 1.20 / 10.0) * 10)
            qty = 4 + (e_idx % 5)
            total_clp = qty * billed_price
            day = 210 + e_idx * 5
            po_id = f"PO-EXP-{e_idx:03d}"
            inv_id = f"INV-EXP-{e_idx:03d}"
            purchase_orders.append(
                {
                    "po_id": po_id,
                    "supplier_id": supplier_id,
                    "sku_id": sku,
                    "unit_id": UNITS[e_idx % len(UNITS)],
                    "po_day": day,
                    "po_date": _iso_from_day(day),
                    "qty_ordered": qty,
                    "unit_price_clp": billed_price,
                    "total_clp": total_clp,
                    "contract_id": c["contract_id"],
                }
            )
            invoices_receipts.append(
                {
                    "invoice_id": inv_id,
                    "invoice_number": f"FAC-EXP-{e_idx:03d}",
                    "po_id": po_id,
                    "contract_id": c["contract_id"],
                    "supplier_id": supplier_id,
                    "sku_id": sku,
                    "unit_id": UNITS[e_idx % len(UNITS)],
                    "invoice_day": day + 1,
                    "invoice_date": _iso_from_day(day + 1),
                    "qty_billed": qty,
                    "qty_received": qty,
                    "unit_price_clp": billed_price,
                    "total_clp": total_clp,
                }
            )
            ground_truth["EXPIRED_CONTRACT_BILLING"][inv_id] = int((billed_price - bp) * qty)

    return {
        "seed": seed,
        "synthetic": True,
        "utm_clp_ref": UTM_CLP_DEC_2026,
        "split_threshold_clp": SPLIT_THRESHOLD_CLP,
        "contracts": contracts,
        "purchase_orders": purchase_orders,
        "invoices_receipts": invoices_receipts,
        "ground_truth": ground_truth if include_anomalies else {k: {} for k in ground_truth},
    }


def generate_dataset(seed: int = 20261219) -> dict[str, Any]:
    """Generate synthetic dataset with controlled injected anomalies and ground truth."""
    return _build_base_dataset(seed, include_anomalies=True)


def generate_clean_dataset(seed: int = 20261219) -> dict[str, Any]:
    """Generate negative-control synthetic dataset with zero anomalies."""
    return _build_base_dataset(seed, include_anomalies=False)
