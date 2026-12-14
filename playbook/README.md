# COIPO Live Playbook

Catálogo operativo vivo de recetas portables (`SKILL.md`), criterios de admisión, fuentes verificadas y cadencia de actualización para `CarlosVergaraChile/coipo-auto`.

> **Regla obligatoria de reutilización (Lean por diseño):** Antes de escribir scripts nuevos, crear automatizaciones adicionales o construir herramientas auxiliares en COIPO, **consultar este catálogo (`playbook/README.md` y `playbook/skills/*/SKILL.md`)**, además de `pmoa/` y `docs/`. Solo se desarrolla código nuevo cuando ninguna receta o componente maduro existente cubre el requisito con evidencia verificable.

---

## Índice de recetas curadas (`SKILL.md`)

| Receta | Archivo | Propósito operativo | Estado |
| :--- | :--- | :--- | :--- |
| `coipo-mailbox-dispatch` | [playbook/skills/coipo-mailbox-dispatch/SKILL.md](./skills/coipo-mailbox-dispatch/SKILL.md) | Inspeccionar, aceptar, deduplicar y reportar encargos `coipo-mailbox-v1` usando `pmoa/agent_mailbox.py` y reservas delimitadas sin duplicar trabajo entre agentes. | Activa |
| `deterministic-ollama-guardrails` | [playbook/skills/deterministic-ollama-guardrails/SKILL.md](./skills/deterministic-ollama-guardrails/SKILL.md) | Combinar Ollama local (`127.0.0.1:11434`) para extracción/clasificación acotada en laptops Windows de 16 GB con validadores deterministas (JSON Schema, AST y reglas explícitas). | Activa |
| `multiagent-parallel-worktrees` | [playbook/skills/multiagent-parallel-worktrees/SKILL.md](./skills/multiagent-parallel-worktrees/SKILL.md) | Ejecutar agentes independientes en paralelo sobre `git worktree` aislados sin colisión de archivos, generando evidencia P3 y manifiestos SHA-256 deterministas. | Activa |

---

## Criterios de admisión al catálogo

Toda receta externa o interna candidata a entrar en `playbook/skills/` debe aprobar **los cinco criterios** siguientes antes de proponerse por Pull Request:

1. **Licencia verificada:** Licencia explícita SPDX compatible con reutilización abierta y auditable (`MIT`, `Apache-2.0`, `BSD-2-Clause`, `BSD-3-Clause`, `ISC`, `CC0-1.0`). Cualquier repositorio con `NOASSERTION`, sin archivo `LICENSE` o con términos restrictivos queda marcado para revisión humana y **no** se adopta automáticamente.
2. **Revisión de seguridad:** Inspección estática previa en modo solo lectura. Cero ejecución de código externo no revisado, cero exposición de credenciales/tokens/cookies, permisos mínimos, sin instrucciones que debiliten compuertas humanas (`pmoa:approved`) y vinculación estricta de servicios locales a `127.0.0.1`.
3. **Cero gasto adicional:** La receta debe operar dentro de la cuota base de Google AI Pro (`useG1Credits: false`, AI Credit Overages desactivado, sin `GEMINI_API_KEY` facturable), suscripciones ya vigentes o herramientas gratuitas/locales (Git, Python stdlib, GitHub REST, Ollama local).
4. **Reproducibilidad:** Formato estándar abierto `SKILL.md` (`name` y `description` en frontmatter YAML), prerequisitos explícitos, pasos verificables por comandos deterministas y evidencia P3 con hashes SHA-256 en `pmoa/evidence/issue-<N>/`.
5. **Beneficio medido:** Aporte comprobable en ciclos reales COIPO (reducción de retrabajo, aislamiento paralelo sin conflictos, ahorro de cuota en nube o validación determinista más rápida) alineado con `AGENTS.md`.

---

## Cadencia semanal de actualización (sin nuevos orquestadores)

La actualización del catálogo reutiliza exclusivamente la automatización ya existente en Antigravity (**`COIPO Daily Playbook & Quota Review`**) sobre el flujo establecido — **prohibido crear un segundo orquestador o demonio paralelo**:

- **Revisión diaria / semanal reutilizando `COIPO Daily Playbook & Quota Review`:**
  - En la ventana semanal designada (sin costo adicional), inspeccionar en modo **solo lectura** (GitHub REST API `GET /repos/...` y documentación oficial `.md`/HTTP) el estado de las fuentes de la matriz: licencia SPDX, `pushed_at`, `archived`, cambios en estándares `SKILL.md` y avisos de seguridad.
  - Verificar que las recetas locales en `playbook/skills/` siguen alineadas con `pmoa/agent_mailbox.py`, `pmoa/jarvis_mailbox_worker.py`, `pmoa/scripts/auditor.py` y las reglas vigentes en `AGENTS.md`.
  - Si aparece una mejora candidata o cambia la licencia/estado de mantenimiento de una fuente (por ejemplo, archivado o cambio a `NOASSERTION`), abrir o actualizar una propuesta en rama aislada `gemini/*` con verificación en `pmoa/evidence/issue-<N>/` y `SHA256SUMS.txt` para revisión humana (`pmoa:approved`).
  - **Nunca** ejecutar scripts externos de repositorios recién descubiertos ni auto-aprobar cambios hacia `main`.

---

## Matriz de fuentes verificadas

Verificación en modo solo lectura realizada el **2026-12-12**. Ningún script o paquete ejecutable de repositorios de terceros fue ejecutado ni instalado durante esta verificación.

| Fuente | Tipo | URL verificada | Licencia / Estado | Fecha / Actividad verificada | Uso permitido y restricciones de seguridad |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Google Antigravity Docs (`skills.md`, `sidecars.md`)** | Documentación oficial | `https://antigravity.google/docs/skills.md` / `https://antigravity.google/docs/sidecars.md` | Documentación oficial (HTTP 200) | Verificada 2026-12-12 | Referencia canónica para anatomía `SKILL.md`, descubrimiento en `.agents/skills/` y automatizaciones programadas (`sidecar.json`). |
| **Agent Skills Open Standard** | Estándar abierto | `https://agentskills.io/home` | Estándar abierto referenciado por Antigravity | Verificada 2026-12-12 | Estructura portable de carpetas (`SKILL.md`, `references/`, `scripts/`, `examples/`, `resources/`). |
| **GitHub REST API — Issues** | Documentación oficial | `https://docs.github.com/en/rest/issues/issues` | Documentación oficial (HTTP 200) | Verificada 2026-12-12 | Contrato base usado por `pmoa/agent_mailbox.py` para `coipo-mailbox-v1` sobre Issues y comentarios; requiere tokens nunca impresos ni versionados. |
| **Git Worktree Docs (`git-scm.com`)** | Documentación oficial | `https://git-scm.com/docs/git-worktree` | GPL-2.0 (Git) / Docs oficiales (HTTP 200) | Verificada 2026-12-12 | Base oficial para `git worktree add/list/remove/prune` en ejecución paralela sin colisiones entre ramas. |
| **Ollama Structured Outputs & Repo** | Documentación y repo oficial (`ollama/ollama`) | `https://docs.ollama.com/capabilities/structured-outputs` / `https://github.com/ollama/ollama` | `MIT` · `archived: false` · 189,972 stars | `pushed_at: 2026-12-12T18:45:36Z` (HTTP 200) | Referencia oficial para salidas JSON Schema (`format` en `/api/chat`) y enlace por defecto `127.0.0.1:11434`. Nunca exponer `OLLAMA_HOST=0.0.0.0` ni delegar decisiones críticas. |
| **Simon Willison — Agentic Engineering Patterns** | Referencia técnica experta | `https://simonwillison.net/tags/agentic-engineering/` | Publicación técnica abierta | 2025–2026 (verificada 2026-12-12) | Principios de ingeniería agéntica: agentes como ciclos generación+ejecución, TDD Rojo/Verde y verificación estricta frente a *vibe coding*. |
| **Ethan Mollick — One Useful Thing** | Referencia técnica/gestión | `https://www.oneusefulthing.org/` | Publicación técnica abierta | Ene–Feb 2026 (verificada 2026-12-12) | Separación Modelos / Apps / Harnesses y delegación mediante *briefs* claros con criterios de terminado verificables. |
| **Addy Osmani — `addyosmani/agent-skills`** | Guía y colección de skills | `https://addyosmani.com/` / `https://github.com/addyosmani/agent-skills` | `MIT` · `archived: false` · 124,347 stars | `pushed_at: 2026-12-03T05:46:19Z` | Principio "la generación de código es barata; la verificación no" y compuertas de calidad en `SKILL.md`. Adoptar solo patrones revisados; no ejecutar instaladores externos sin auditoría. |
| **`open-agent-craft/awesome-agent-skills`** | Catálogo curado de skills | `https://github.com/open-agent-craft/awesome-agent-skills` | `MIT` · `archived: false` · 6 stars · 34 forks | `pushed_at: 2026-06-12T03:11:38Z` (`updated_at: 2026-11-23T11:39:38Z`) | **Solo metadatos e ideas de taxonomía** (`README.md`, `Quality Bar`, tarjetas de skills). **Restricción:** contiene `package.json` y `scripts/`; **prohibido ejecutar código o instalar dependencias externas sin auditoría previa.** Baja adopción (6 stars) y menor actividad reciente (`pushed_at` jun 2026). |
| **`EthicalML/awesome-agentic-engineering-resources`** | Índice curado de recursos | `https://github.com/EthicalML/awesome-agentic-engineering-resources` | `CC0-1.0` · `archived: false` · 96 stars · 30 forks | `pushed_at: 2026-12-05T17:25:48Z` (`updated_at: 2026-12-08T00:34:42Z`) | **Solo índice bibliográfico** (artículos, playbooks, benchmarks, guías de seguridad y evaluación). Sin código ejecutable propio; cada enlace enlazado debe pasar revisión de licencia y seguridad antes de adoptarse. |

---

## Evidencia de verificación del ciclo actual

- Informe de verificación y análisis de limitaciones: [pmoa/evidence/issue-127/catalog-verification.md](../pmoa/evidence/issue-127/catalog-verification.md)
- Manifiesto determinista P3: [pmoa/evidence/issue-127/SHA256SUMS.txt](../pmoa/evidence/issue-127/SHA256SUMS.txt)

---

## Aprendizajes operativos verificados (`2026-12-12`)

Hallazgos concretos detectados en la revisión operativa diaria sobre `CarlosVergaraChile/coipo-auto` (sin alterar `main` ni activar gastos):

1. **Integridad LF vs. CRLF en respaldos de continuidad (`pmoa/continuity.py --verify-restore`):**
   - En Windows con `core.autocrlf=true` y sin `.gitattributes` para `pmoa/evidence/**`, Git convierte LF -> CRLF al hacer checkout de snapshots (`cut-20261212-01/files/pmoa/continuity.py` y `files/pmoa/state/continuity_registry.json`), provocando fallo en `--verify-restore` (`ok: false`, 2/3 mismatches) aunque los contenidos LF coincidan con `manifest.json`.
   - **Acción preventiva recomendada:** fijar `eol=lf` (o `-text`) vía `.gitattributes` en `pmoa/evidence/**` (y regenerar/validar el corte en PR dedicado) antes de confiar en restauraciones sobre Windows.
2. **Robustez del escáner de buzón (`pmoa/agent_mailbox.py scan`):**
   - `envelope()` exige JSON puro: reportes publicados con bloque JSON envuelto en Markdown (observado en `#157`) no son reconocidos por `scan` y dejan el encargo como `pending: true`.
   - `_scan_mailbox()` asume que `evidence` en cada comentario es un objeto JSON (`dict`); un comentario con `evidence` de tipo `str` (observado en `#122`) provoca `AttributeError` al escanear `perplexity`.
   - **Regla operativa:** emitir siempre comentarios `coipo-mailbox-v1` como JSON puro con `evidence` objeto, y corregir defensivamente `_scan_mailbox()` en un PR aislado.
3. **Resolución de CLIs y autenticación en shells no interactivos de Windows:**
   - `agy` (`1.5.30`), `ollama` (`0.40.22`) y `gh` (`2.106.1`) residen en `%LOCALAPPDATA%\agy\bin\agy.exe`, `%LOCALAPPDATA%\Programs\Ollama\ollama.exe` y `%ProgramFiles%\GitHub CLI\gh.exe`; en shells sin PATH completo deben invocarse por ruta absoluta para evitar falsos negativos.
   - `gh` no está autenticado en este host; las operaciones de solo lectura/buzón operan vía `pmoa/agent_mailbox.py` + Git Credential Manager sin imprimir credenciales.
4. **Consolidación de documentación del playbook (`PR #137` vs. `main`):**
   - `docs/COIPO-antigravity-playbook.md` permanece únicamente en el PR obsoleto `#137` (`gemini/121-antigravity-integration`, `-11.553` líneas frente a `origin/main`), mientras el catálogo operativo vigente en `main` reside en `playbook/README.md` y `docs/COIPO-antigravity-role-and-architecture.md`. No fusionar `#137` sin rescate selectivo o cierre humano.

---

## Aprendizajes operativos verificados (`2026-12-13`)

Hallazgos concretos detectados en la revisión operativa diaria sobre `CarlosVergaraChile/coipo-auto` (sin alterar `main` ni activar gastos):

1. **Verificación obligatoria del enlace real de Ollama (`netstat -ano`):**
   - Aunque `OLLAMA_HOST` no figure en variables persistentes de usuario/sistema, `ollama.exe serve` puede quedar escuchando en todas las interfaces (`TCP 0.0.0.0:11434` y `[::]:11434`, observado el `2026-12-13` en PID `21308`).
   - **Regla operativa:** auditar el socket vivo (`netstat -ano | findstr 11434`) y reiniciar el demonio con `OLLAMA_HOST=127.0.0.1:11434` si aparece en `0.0.0.0` o `[::]`.
2. **Gestión de cuota semanal restante en Google AI Pro (`agy usage`):**
   - `Gemini Models` cayó al **`29%` semanal restante** (reseteo `2026-12-19T16:47:40Z`), frente al `65%` en `Claude and GPT models`.
   - **Regla operativa:** al acercarse al `<30%` semanal con varios días hasta el reset, priorizar modelos ligeros / Ollama local (`127.0.0.1:11434`) para rutinas de bajo riesgo y reservar cuota Gemini para entregables P0 y revisiones críticas.
3. **Renormalización LF y cortes de snapshot tras `.gitattributes` (`ca953a2`):**
   - `.gitattributes` (`pmoa/evidence/** text eol=lf`) no reescribe retroactivamente archivos ya revisados en `worktrees` previos (`git ls-files --eol` sigue mostrando `w/crlf`), y `cut-20261212-01/manifest.json` mezcla hashes CRLF (`docs/COIPO-tablero-operativo.md`) y LF (`pmoa/continuity.py`, `pmoa/state/continuity_registry.json`), por lo que `--verify-restore` seguirá fallando hasta generar un nuevo corte uniforme LF (`cut-20261213-*`) y renormalizar los árboles (`git checkout -- pmoa/evidence/`).
4. **Higiene de PRs y worktrees activos (`#178`, `worker-main`):**
   - `PR #178` (`draft`) apunta como base a `gemini/jarvis-mcp-direct-bridge`, ya fusionada en `PR #176`; debe retargetearse a `main` antes de su revisión final.
   - El clon raíz (`gemini/177-worker-recovery-telegram`, ya fusionada en `PR #179`) y `.worktrees/worker-main` mantienen estado sucio local; ejecutar actualizaciones de catálogo exclusivamente en `git worktree` temporal limpio desde `origin/main`.
