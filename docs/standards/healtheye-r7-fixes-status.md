# Estado de Parches Propuestos para HealthEye v10 Lab R7 (`F1–F9`)

**Fecha de verificación:** `2026-12-12` (`gemini/ingest-bundle-20261212`)  
**Veredicto:** **YA INTEGRADO EN `CarlosVergaraChile/healtheye-lab` (`main`) vía PR #36 (`77f5420cf70736bba98c2f3fa328f7f49c0a7427`) — NO RE-APLICAR.**

## 1. Deduplicación de archivos recibidos
- `fixes_proposed.patch` y `fixes_proposed_(1).patch` son idénticos línea por línea (`126` líneas, parche sobre `r7_2a2/des_schedule_simulator.py`, `multi_week_rolling_horizon.py`, `interventions_optimizer.py`, `scientific_inputs.py`).
- Todos esos arreglos (`F1`, `F2`, `F5`, `F6`, `F9`, además de remediaciones de PR `#36` y la auditoría en PR `#38` / `#39`) **ya quedaron fusionados en `healtheye-lab/main` el `2026-12-12`**.

## 2. Decisiones pendientes registradas en la auditoría
- **`F4` (censo residual en horizonte rodante):** requiere diseño acordado de contrato `end_state_census` entre `ProcessDESEngine.run()` y `multi_week_rolling_horizon.py`.
- **`F8` (costo contable vs. fricción de horas bloqueadas en `STANDALONE_FULL_COSTING`):** requiere decisión explícita del responsable técnico sobre reportarlo separado del margen contable o mantenerlo solo en modo delta.
- **`matrix` / `40` pruebas de Claude:** vinculables a `healtheye-lab` PR `#37` (`SimPy CI`) + suite `r7_2a2/tests/` en runner Linux con `scipy` y `ortools`.
