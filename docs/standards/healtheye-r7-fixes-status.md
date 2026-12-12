# Estado y Decisión Técnica — Parches HealthEye v10 Lab R7 (`F1–F9`)

**Fecha de verificación:** `2026-12-12` (`gemini/ingest-bundle-20261212`)  
**Veredicto y decisión técnica adoptada:** **TODOS LOS HALLAZGOS `F1, F2, F4, F5, F6, F8, F9` ESTÁN RESUELTOS EN `CarlosVergaraChile/healtheye-lab/main` (vía PR `#36` + `#39`).**

---

## 1. Deduplicación de archivos recibidos
- `fixes_proposed.patch` y `fixes_proposed_(1).patch` son idénticos línea por línea (`126` líneas, parche parcial de `F1, F2, F5, F6, F9`). **NO re-aplicar**: esos cambios ya forman parte de `healtheye-lab/main`.

## 2. Verificación directa en `CarlosVergaraChile/healtheye-lab` `origin/main` (`3cf8f32`)
Inspección directa de los módulos tras fusionar `#37 -> #36 -> #31 -> #32 -> #33 -> #34 -> #35 -> #38 -> #39`:
- **`F1`, `F2`, `F5`, `F6`, `F9`:** aplicados e integrados mediante PR `#36` (`77f5420c`).
- **`F4` (arrastre de censo post-op en horizonte rodante):** **RESUELTO en `r7_2a2/multi_week_rolling_horizon.py`** mediante `next_ward, next_icu = des_eng.next_census` y asignación `ward, icu = next_ward, next_icu` entre semanas consecutivas.
- **`F8` (doble cargo contable de horas bloqueadas en `STANDALONE_FULL_COSTING`):** **RESUELTO y adoptada como regla canónica en `r7_2a2/economic_evaluator.py`**: `total_cost = fsum((effective_fixed, intervention_weekly_cost_clp, marginal_variable_total, incurred_cancel_cost))`. El costo de oportunidad por horas bloqueadas (`avoidable_blocking_cost`) se reporta aparte en `opportunity_cost_or_blocking_clp` sin restarse del margen contable neto (`accounting_net_margin_clp`).

## 3. Siguiente paso técnico
- Las 40 pruebas normalizadas en `docs/standards/Claude_matriz_40_normalizada.csv` quedan listas para ejecutarse en runner Linux CI (`scipy` + `ortools` + `simpy`), separando explícitamente `AQ-*` hidráulico/sanitario de `AquaEye` salmonicultura.
