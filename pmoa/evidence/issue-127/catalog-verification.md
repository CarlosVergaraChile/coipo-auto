# COIPO Issue #127 · Verificación del Catálogo Vivo y Recetas (`coipo-playbook-20261212`)

- **Issue / Request ID:** `#127` (`request_id: coipo-playbook-20261212`)
- **Rama y worktree:** `gemini/127-live-playbook` en `wt-127` (base `8d66353`)
- **Fecha de verificación:** `2026-12-12`
- **Alcance de escritura:** Exclusivamente `playbook/` y `pmoa/evidence/issue-127/` (sin modificar `docs/COIPO-antigravity-playbook.md`, `pmoa/agent_mailbox.py` ni archivos de otros encargos).

---

## 1. Verificación en modo solo lectura de repositorios y fuentes externas

Todas las consultas se realizaron exclusivamente mediante `GET` / `HEAD` de solo lectura (GitHub REST API, `raw.githubusercontent.com` y cabeceras HTTP de documentación oficial). **No se clonó ni se ejecutó código de ningún repositorio externo.**

| Repositorio / Fuente | SPDX / Licencia | `archived` | Stars / Forks | `pushed_at` / Commit observado | Resultado de revisión |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `open-agent-craft/awesome-agent-skills` | `MIT` (`LICENSE` SHA `b527d789be50064e3243195fd8a1520d7610f1d6`) | `false` | `6` / `34` | `2026-06-12T03:11:38Z` (`178e9656e4f715fac68d352cac0bc11332f654b1`) | Aceptado **solo como referencia de taxonomía y Quality Bar**. Contiene `package.json`, `package-lock.json`, `tsconfig.json` y `scripts/`, por lo que su código no fue ejecutado. |
| `EthicalML/awesome-agentic-engineering-resources` | `CC0-1.0` (`LICENSE` SHA `0e259d42c996742e9e3cba14c677129b2c1b6311`) | `false` | `96` / `30` | `2026-12-05T17:25:48Z` (`5ff52ba0a757f93e81f60767f4d05252ecc044c3`) | Aceptado **solo como índice curado de lecturas y recursos** (`README.md`, `NOTES.md`, `CITATION.cff`). No contiene código ejecutable en el árbol raíz. |
| `ollama/ollama` | `MIT` | `false` | `189,972` / N/A | `2026-12-12T18:45:36Z` | Referencia oficial verificada para API local (`127.0.0.1:11434`) y salidas estructuradas (`format` JSON Schema). |
| `addyosmani/agent-skills` | `MIT` | `false` | `124,347` / N/A | `2026-12-03T05:46:19Z` | Referencia verificada para patrón de skills con compuertas de verificación; no se ejecutó ningún instalador externo. |
| Documentación oficial HTTP `HEAD`/`GET` (`200`) | Oficial | N/A | N/A | `2026-12-12` | Verificado HTTP `200` en `https://antigravity.google/docs/skills.md`, `https://antigravity.google/docs/sidecars.md`, `https://docs.ollama.com/capabilities/structured-outputs`, `https://git-scm.com/docs/git-worktree` y `https://docs.github.com/en/rest/issues/issues`. |

### Por qué NO se ejecutó código externo sin revisión

1. **Riesgo de cadena de suministro y scripts no auditados:** `open-agent-craft/awesome-agent-skills` incluye `package.json`, `package-lock.json` y una carpeta `scripts/` con código Node/TypeScript de terceros. Ejecutar `npm install` o scripts externos sin auditoría línea por línea viola `AGENTS.md` (seguridad por diseño, dependencias revisadas y cero ejecución no verificada).
2. **Riesgo de inyección de instrucciones y permisos inseguros:** Los catálogos externos enlazan repositorios heterogéneos de terceros (incluyendo instrucciones `SKILL.md` o herramientas CLI). Como documenta el propio `Quality Bar` de `awesome-agent-skills`, existen riesgos de permisos inseguros por defecto o abuso de herramientas; por ello solo se inspeccionaron metadatos y secciones documentales en solo lectura.
3. **Principio Lean y cero costo:** COIPO reutiliza capacidades nativas ya verificadas (`pmoa/agent_mailbox.py`, `git worktree`, Python stdlib y Antigravity Skills/Automations) en lugar de instalar dependencias externas innecesarias.

---

## 2. Aplicación real de las 3 recetas en el ciclo paralelo COIPO (`#139`, `#135`, `#127`)

Inspección directa de `git worktree list` ejecutada en esta sesión sobre el repositorio local:

- `C:/Users/LENOVO T495/.gemini/antigravity/scratch/coipo-auto` -> rama `gemini/138-140-autonomy-p0` (`66db980`, despacho de buzón y cartera con cuota verificada)
- `C:/Users/LENOVO T495/.gemini/antigravity/brain/543c4f67-129b-47b7-b5ff-06281d2b55cf/scratch/wt-127` -> rama `gemini/127-live-playbook` (`8d66353`, Issue `#127`)
- `C:/Users/LENOVO T495/.gemini/antigravity/brain/543c4f67-129b-47b7-b5ff-06281d2b55cf/scratch/wt-135` -> rama `gemini/135-ollama-guardrails` (`8d66353`, Issue `#135`)
- `C:/Users/LENOVO T495/.gemini/antigravity/brain/543c4f67-129b-47b7-b5ff-06281d2b55cf/scratch/wt-139` -> rama `codex/139-agent-heartbeat` (`8d66353`, Issue `#139`)

Cómo se aplicaron las tres recetas en este ciclo paralelo:

1. **`coipo-mailbox-dispatch` (`playbook/skills/coipo-mailbox-dispatch/SKILL.md`):**
   - La coordinación entre `#139` (`codex/*`), `#135` (`gemini/*`), `#127` (`gemini/*`) y `#138`/`#140` mantiene partición explícita de encargos (`request_id: coipo-playbook-20261212` para `#127`) sobre el protocolo `coipo-mailbox-v1` definido en `pmoa/agent_mailbox.py` (`PROTOCOL`, `PREFIX`, `STATUSES`, `parse_issue`) y la deduplicación/fencing de `pmoa/jarvis_mailbox_worker.py` (`request_key`, `fingerprint`, `LEASE_SECONDS = 900`), evitando duplicar trabajo entre Codex y Gemini y sin crear un segundo orquestador.
2. **`deterministic-ollama-guardrails` (`playbook/skills/deterministic-ollama-guardrails/SKILL.md`):**
   - Define el contrato operativo alineado con el alcance paralelo de `#135` (`gemini/135-ollama-guardrails` en `wt-135`) sin invadir ni editar sus archivos: Ollama estrictamente en `127.0.0.1:11434`, presupuesto acotado para laptop Windows de 16 GB RAM, salidas `format` JSON Schema, validación determinista en Python (esquema + evaluador AST seguro sin `eval()`) y escalamiento ante fallo. En `#127` la verificación del catálogo se mantuvo 100 % determinista (REST API + hashes SHA-256) sin consumir tokens LLM en la auditoría P3.
3. **`multiagent-parallel-worktrees` (`playbook/skills/multiagent-parallel-worktrees/SKILL.md`):**
   - Aplicada directamente en la ejecución de `#127`: el trabajo ocurrió dentro del worktree aislado `wt-127` (`gemini/127-live-playbook`), con partición disjunta estricta (`playbook/` y `pmoa/evidence/issue-127/`), sin tocar `wt-135`, `wt-139`, `coipo-auto` ni `main`, sin ejecutar `git push`, y cerrando con manifiesto determinista `SHA256SUMS.txt`. (Al momento de la inspección en `wt-127`, `wt-135` y `wt-139` figuraban en `git worktree list` sobre `8d66353` sin interferencia de archivos hacia `wt-127`).

---

## 3. Requisitos y limitaciones observadas

- **Requisitos operativos:**
  - Cumplir `AGENTS.md` (ramas aisladas, evidencia P3 determinista en `pmoa/evidence/issue-<N>/`, revisión humana `pmoa:approved` antes de fusionar a `main` y cero gastos adicionales).
  - Mantener activa la automatización existente **`COIPO Daily Playbook & Quota Review`** para la revisión semanal del catálogo sin introducir nuevos orquestadores.
  - Para uso local de `deterministic-ollama-guardrails`, contar con Python 3, Ollama ligado únicamente a `127.0.0.1:11434` y memoria suficiente dentro de los 16 GB del equipo Windows (un solo modelo compacto cargado por vez).
- **Limitaciones registradas:**
  - `open-agent-craft/awesome-agent-skills` presenta baja adopción (`6` stars) y último push de código el `2026-06-12`; sus archivos en `scripts/` requieren auditoría completa antes de cualquier ejecución futura.
  - `EthicalML/awesome-agentic-engineering-resources` (`CC0-1.0`) es un índice de referencias externas; cada enlace listado conserva su propia licencia y términos originales que deben verificarse individualmente antes de adoptarse.
  - La consulta anónima a `api.github.com` está sujeta a límites de tasa por IP; en ejecuciones semanales automatizadas conviene usar la autenticación GitHub ya configurada sin exponer el token.
  - Los metadatos de repositorios externos (licencia, `archived`, `pushed_at`) cambian con el tiempo, por lo que ninguna receta derivada debe fusionarse sin re-verificar en la fecha del PR y sin aprobación humana.
