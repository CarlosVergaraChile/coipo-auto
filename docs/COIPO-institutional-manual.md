# Manual Organizacional e Institucional COIPO (v1.0)

**Repositorio fuente de verdad:** `CarlosVergaraChile/coipo-auto`  
**Issues de mandato:** `#159` (`coipo-lean-institutional-memory-20261212`), `#162` (`coipo-capability-router-20261212`), `#157`, `#150`  
**Fecha de corte:** `2026-12-12` (`2026-12-13T01:20Z`)

---

## 1. Propósito y Principios Rectores
COIPO es el sistema operativo de ingeniería, investigación y entrega comercial de **Carlos Vergara del Río**, subordinado estrictamente a clientes, compromisos verificables e ingresos (HealthEye, QxFlow, AquaEye, PostalEye).
- **Reglas no compensables:** `AGENTS.md` (protección de `main`, evidencia SHA-256, cierre humano `pmoa:approved`), cero gastos adicionales sin autorización (`useG1Credits=false`, sin `GEMINI_API_KEY` ni `OPENAI_API_KEY`), cero exposición de credenciales/PII, exclusión total de repositorios de Carlos Solar, y **MOP suspendido**.
- **Sistema de gestión Lean / TPS / Six Sigma (PR `#166`):** DMAIC, PDCA, Kanban/WIP con leases fenced, Jidoka/Andon (`DESCONOCIDO` ante heartbeat vencido en lugar de `0%` falso), Poka-Yoke (validadores deterministas), Gemba y mejora continua obligatoria cuando no haya encargos comerciales pendientes.

---

## 2. Historia Cronológica Verificable (Hechos vs. Propuestas)

| Hito / Corte | Estado | Hecho verificable en GitHub / Drive |
|---|---|---|
| **Base PMOA + Paperclip RC1 (`#104/#107`)** | Fusionado en `main` | `pmoa/agent_mailbox.py`, `pmoa/paperclip.py`, `pmoa/jarvis_mailbox_worker.py`. |
| **JARVIS v0.7 + Buzón (`#115`, `#118`)** | Fusionado en `main` | `8d66353` — recepción `coipo-mailbox-v1` y pruebas de buzón. |
| **Autonomía P0 (`#138–#140`, `#142–#146`)** | Integrado | Títulos con sufijo en `agent_mailbox.py`, `agent_heartbeat.py`, `coipo_dispatcher.py`, `ollama_guardrails.py`, `playbook/`. |
| **Continuidad, Biblioteca y Rol (`#154–#158`, `#161`)** | Fusionado en `main` (`af5592b`) | `pmoa/continuity.py`, `pmoa/bibliotecaria.py`, `docs/COIPO-archive-guideline.md`, `docs/COIPO-antigravity-role-and-architecture.md`. |
| **Verificación Paperclip (`#164`)** | PR `#167` abierto | Correcciones en `pmoa/paperclip.py`; ejecución real del binario Linux `paperclipai@2026.1207.0` pendiente en `ubuntu-24.04` / WSL2 (**propuesta/pendiente**). |
| **Activación Capataz (`#159`, `#162`)** | En ejecución (esta rama) | Pruebas individuales en vivo (`codex`, `gemini`, `claude`, `ollama_local`), `pmoa/capataz.py`, telemetría en `cockpit_summary.json` + `docs/index.html`, continuidad 24/7. |
| **Estándar Claude 40/46 pruebas** | **Propuesta pendiente** | `docs/standards/claude-scientific-standard.md` (`1%`, `1e-9`, `30` réplicas, `IC 95%`) sin ejecución en simuladores y con desajuste `AQ-*` pendiente de separación. |

---

## 3. Organigrama Funcional y Separación de Responsabilidades

1. **Dirección y Aprobación Humana (`Carlos Vergara del Río`):** decisiones comerciales, `pmoa:approved`, fusiones que disparan producción (`PR #119`, `ingenieriadegestion-web#2`), credenciales y gastos.
2. **Estrategia y Validación GPT (`ChatGPT`):** definición de encargos vía `coipo-mailbox-v1`, auditoría matemática/lógica independiente y validación cruzada.
3. **Capataz Operativo bajo COO (`Antigravity / Gemini` + `pmoa/capataz.py`):**
   - Gestiona pull/WIP, leases fenced (`HeartbeatRegistry`), detección de bloqueos, cuotas reales (`agy usage`), tablero (`cockpit_summary.json` + `docs/index.html`) y reasignación segura sin solapar ramas de Codex ni entregas comerciales.
4. **Ejecutores Especializados (verificados vs. manuales):**
   - **Codex (`codex-cli 0.175.0`, `on_demand_verified`):** ramas `codex/*` y satélites comerciales (`#160`, `#151`).
   - **Claude (`agy CLI claude-sonnet-5-5`, `on_demand_verified`):** validación científica/metodológica independiente (`#129`, `#136`).
   - **Gemini (`agy CLI gemini-4-hydrogen/neon`, `autonomous_verified`):** coordinación operativa, Playbook, evidencia y verificaciones (`#164`, `#159`, `#162`).
   - **Ollama Local (`127.0.0.1:11434`, `autonomous_verified`):** QA JSON acotado y clasificación preliminar respaldada por reglas deterministas.
   - **GitHub Actions:** CI determinista en PRs y workflows `workflow_dispatch`.
   - **DeepSeek / Meta AI / Work (`manual_only`):** sin canal automatizado local autorizado; requieren relevo manual/ChatGPT. **Perplexity (`frozen_by_policy`):** congelado hasta `2026-12-19`.
5. **Funciones Transversales Permanentes:**
   - **Biblioteca y Gestión del Conocimiento:** custodia en Drive privado (`153n0_D9FaVwqAczYdiCEXCsuL3nJKjr2` / `1lLzq-HZYceZW9SlCjMLsu8rJPkChHXNB`), código/evidencia en GitHub, `pmoa/bibliotecaria.py`, `docs/COIPO-archive-guideline.md` (evaluación de `markitdown`/`docling` en PR `#169`).
   - **Investigación e Innovación Tecnológica:** `playbook/`, auditoría de herramientas externas (`#162`) bajo regla de madurez mainstream y cero dependencias sin revisar.

---

## 4. Transición Reversible a JARVIS Lean (Matriz de Paridad y Rollback)

| Capacidad actual en `pmoa/` / `jarvis/` | Sustituto nativo / ligero | Estado de paridad | Condición de retiro / Rollback |
|---|---|---|---|
| Buzón y estado compartido (`pmoa/agent_mailbox.py`, `jarvis_coordination.py`) | GitHub Issues + `coipo-mailbox-v1` + `ContinuityCoordinator` | **Paridad demostrada** | Mantener `agent_mailbox.py` como interfaz común; rollback: sin cambios requeridos. |
| Cola y corazón (`pmoa/jarvis_mailbox_worker.py`, `agent_heartbeat.py`) | Antigravity Sidecars + Windows Task `COIPO-Capataz-Heartbeat` + `pmoa/capataz.py` | **Paridad parcial** (dependencia de equipo encendido para cron local; Actions cubre repositorios) | Preservar `jarvis_backend` Cloud Run y `jarvis/` Hostinger intactos hasta validar 7 días sin pérdida de tareas. |
| Tablero de carga y aprobaciones (`docs/index.html`, `pmoa/scripts/cockpit.py`) | `cockpit_summary.json` + sección de relojitos en `docs/index.html` | **Paridad activa** | Reversible por `git revert` sin tocar producción Hostinger. |
| Conversor documental (`pmoa/bibliotecaria.py`) | Evaluación `markitdown` / `docling` (PR `#169`) | **En evaluación** | Preservar `pmoa/bibliotecaria.py` hasta superar pruebas de fidelidad. |

---

## 5. Registro de Decisiones de Arquitectura (ADR) y Aprendizaje de Segundo Orden

- **ADR-001 (No duplicar orquestador):** Todo despacho usa `pmoa/agent_mailbox.py` + `pmoa/continuity.py` + `pmoa/coipo_dispatcher.py` + `pmoa/capataz.py`.
- **ADR-002 (Fail-closed en cuotas y heartbeats):** Cuota desconocida impide despacho autónomo facturable; heartbeat ausente o vencido muestra `DESCONOCIDO` (nunca `0%` ni `available`).
- **ADR-003 (Topología híbrida federada selectiva):** Control compartido en buzón/registro + ejecución directa por adaptadores verificados (`agy`, `codex`, `ollama_local`), adoptando especificación `a2aproject/A2A` (`Apache-2.0`) y patrones check-gated de `Enderfga/claw-orchestrator` (`MIT`) sin instalar runtimes paralelos.
- **ADR-004 (Aprendizaje de segundo orden liviano):** En la revisión diaria (`COIPO Daily Playbook & Quota Review`), registrar por agente intentos, acuses, latencia, retrabajo y bloqueos, ajustando reglas en `coipo_dispatcher.py` / `sidecar.json` mediante PR auditable.
- **Protocolo de propuestas de mejora:** Todo agente puede proponer mejoras en issue/PR citando brecha medida, costo (`0`), reversibilidad y criterio de aceptación; ninguna propuesta modifica atribuciones ni producción sin aprobación humana.
- **Lectura inicial y actualización incremental:** Todo agente nuevo lee `AGENTS.md`, `README.md`, `docs/COIPO-archive-guideline.md`, `docs/COIPO-tablero-operativo.md` y este manual (`version: v1.0`), actualizándose por PR ante cambios verificados de commit SHA.
