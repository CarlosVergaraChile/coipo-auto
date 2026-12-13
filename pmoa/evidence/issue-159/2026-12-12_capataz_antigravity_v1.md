# 2026-12-12 · COIPO Capataz Operativo P0 · Antigravity · v1

- **Mandato:** `#159` (`coipo-lean-institutional-memory-20261212`), `#162` (`coipo-capability-router-20261212`), `#150`
- **Rama aislada:** `gemini/159-162-capataz-activation` (sin tocar `main`, sin merge ni despliegues, cero gastos adicionales)

## 1. Activación efectiva y pruebas por agente (comprobadas en vivo)
- **`gemini` (`agy.exe --model gemini-4-hydrogen-low`):** `autonomous_verified` (`{"agent":"gemini","ok":true,"probe":"capataz-p0"}`, 27s; cuota `agy usage`).
- **`claude` (`agy.exe --model claude-sonnet-5-5-low`):** `on_demand_verified` (`{"agent":"claude","ok":true,"probe":"capataz-p0"}`, 26s; cuota incluida Google AI Pro; ejecutó protocolo `#129` en `pmoa/evidence/issue-129/claude-audit-20261212.md`).
- **`codex` (`codex.CMD 0.175.0`, `gpt-6-luna`):** `on_demand_verified` (`{"agent":"codex","ok":true,"probe":"capataz-p0"}`, 17s; ejecutó verificación `#151` en `pmoa/evidence/issue-151/codex-archive-ack.json`).
- **`ollama_local` (`127.0.0.1:11434`, `qwen2.5:1.5b`):** `autonomous_verified` (2.98s probe + 7.89s QA de esquema `cockpit_summary.json`).
- **`deepseek`, `meta_ai`, `work` (`manual_only`) y `perplexity` (`frozen_until_2026-12-19`):** sin canal local automatizado ni API gratuita; relojitos en `docs/index.html` muestran **`DESCONOCIDO`** (nunca `0%` ni `available`).

## 2. Continuidad 24/7 y tablero operativo
- **Motor Capataz:** `pmoa/capataz.py` sincroniza `pmoa/state/continuity_registry.json`, `pmoa/state/cockpit_summary.json` (dos ciclos consecutivos reales probados: `capataz-cycle-1-active` WIP `4` -> `capataz-cycle-2-completed` WIP `0`) y relojitos SVG en `docs/index.html`.
- **Continuidad programada:**
  - Antigravity Sidecar `COIPO Mailbox Coordinator`: `CRON_TZ=America/Santiago 0 */3 * * *` (24/7 con compuerta de salida en 1 línea).
  - Tarea programada Windows `COIPO-Capataz-Heartbeat`: cada 15 min (`python -m pmoa.capataz --tick --quiet`, `LastTaskResult: 0`, cero consumo LLM).
- **Documentación y auditoría:** `docs/COIPO-institutional-manual.md`, `docs/COIPO-tablero-operativo.md` (§7) y `pmoa/evidence/issue-162/candidate-audit-and-router.json` (auditoría real HTTP 200 de los 6 repositorios candidatos `#162`).
