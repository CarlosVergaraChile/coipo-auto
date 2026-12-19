# AuditEye Web — Auditoría Determinista de Compras y Facturación (100% Local, `#224`/`#225`)

Aplicación HTML autocontenida **sin backend**, pensada para privacidad por diseño (**Ley N° 21.719**): todos los CSV se procesan exclusivamente en memoria dentro del navegador (`0` CDNs, `0` `fetch()`, `0` subida de datos).

## Paridad Verificada vs. DuckDB 2.0.1 (`pilots/loss_audit_224`)

Ejecuta exactamente las mismas 5 reglas deterministas sobre el dataset sintético `#224` (`seed=20261219`, `40` contratos, `876` POs, `862` facturas):

| Regla | Hallazgos | Monto CLP sintético |
|---|---:|---:|
| `DUPLICATE_INVOICE` | 10 | `$11.630.600` |
| `SPLIT_ORDER_THRESHOLD` (`100 UTM`, `cluster_starts`) | 8 | `$76.852.500` |
| `PRICE_OUTLIER` (mediana *leave-one-out*) | 12 | `$4.294.895` |
| `QTY_OVERBILLING` | 10 | `$12.792.500` |
| `EXPIRED_CONTRACT_BILLING` | 10 | `$1.090.900` |
| **Total** | **50** | **`$106.661.395`** |

- Control negativo limpio: **`0` hallazgos (`0` falsos positivos)**.
- Soporta CSV chileno (`;`) y estándar (`,`), comillas RFC 4180 y fechas ISO (`YYYY-MM-DD`).
- Seguridad: `escapeHtml()` en toda celda renderizada y `sanitizeCsvCell()` neutralizando fórmulas (`=`, `+`, `-`, `@`, `\t`, `\r`) al exportar CSV.

## Pruebas

```bash
node pilots/loss_audit_224_web/test_web_parity.mjs
```
