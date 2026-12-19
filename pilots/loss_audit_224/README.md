# Piloto Sintético de Auditoría de Pérdidas en Compras y Facturación (`#224` / `#225`)

Piloto **100% sintético, determinista y auditable** (sin PII, sin RUTs reales, sin clientes reales) que implementa 5 reglas SQL portables ejecutadas sobre **DuckDB (MIT)** y verificadas por paridad exacta contra **SQLite3**.

## Contrato de Datos (Entrada)

Tres tablas relacionales cargables desde CSV/Parquet/JSON:

| Tabla | Columnas clave | Descripción |
|---|---|---|
| `contracts` | `contract_id`, `supplier_id`, `sku_id`, `agreed_unit_price_clp`, `valid_from_day`, `valid_to_day`, `valid_from`, `valid_to` | Convenios de precio y vigencia. |
| `purchase_orders` | `po_id`, `supplier_id`, `sku_id`, `unit_id`, `po_day`, `po_date`, `qty_ordered`, `unit_price_clp`, `total_clp`, `contract_id` | Órdenes de compra emitidas. |
| `invoices_receipts` | `invoice_id`, `invoice_number`, `po_id`, `contract_id`, `supplier_id`, `sku_id`, `unit_id`, `invoice_day`, `invoice_date`, `qty_billed`, `qty_received`, `unit_price_clp`, `total_clp` | Facturas cruzadas con recepción de bodega. |

## Reglas SQL Deterministas

1. `DUPLICATE_INVOICE`: misma combinación `(supplier_id, sku_id, total_clp)` facturada en `≤ 5` días con distinto `invoice_id`.
2. `SPLIT_ORDER_THRESHOLD`: `≥ 3` órdenes bajo `100 UTM` (`$7.280.200` CLP ref. dic 2026) del mismo `(supplier_id, sku_id)` dentro de `7` días cuya suma supera `100 UTM`.
3. `PRICE_OUTLIER`: `unit_price_clp > 1.35 × median_baseline_price` en ítems con `≥ 5` compras históricas.
4. `QTY_OVERBILLING`: `qty_billed > qty_received` respecto del registro de recepción.
5. `EXPIRED_CONTRACT_BILLING`: factura emitida con `invoice_day > valid_to_day` y recargo `> 10%` sobre el precio convenido.

## Uso Local y Pruebas

```bash
python -m unittest discover -s pilots/loss_audit_224 -v
python -m pilots.loss_audit_224.audit_engine --engine duckdb --out pmoa/evidence/issue-224/pilot_report.json
```

Si `duckdb` no está instalado, `--engine auto` usa `sqlite3` (reportando explícitamente `engine_used: "sqlite"` y `duckdb_version: null`, sin fallback silencioso cuando se solicita `--engine duckdb`).

## Reutilización Multisectorial

| Sector | Aplicación directa de las mismas 5 reglas |
|---|---|
| **Salud (Hospitales / Clínicas)** | Insumos clínicos, implantes, convenios vencidos y fraccionamiento bajo umbral de compra pública. |
| **Acuicultura** | Alimentos, mantenimiento de redes/embarcaciones y diferencias de recepción por centro. |
| **Logística / Operaciones** | Fletes, repuestos, tarifas spot sobre contrato y duplicidad de guías/facturas. |

> **Aviso:** Este paquete no incluye datos reales ni constituye asesoría legal o contable. Los montos de `pilot_report.json` corresponden exclusivamente al generador sintético con semilla reproducible (`seed=20261219`).
