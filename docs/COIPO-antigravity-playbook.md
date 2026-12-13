# COIPO Playbook — Plataforma Google Antigravity, MCP, Permisos y Ollama Local

**Repositorio fuente de verdad:** `CarlosVergaraChile/coipo-auto`  
**Issue de integración:** `#121` (`request_id: gemini-operational-20261212`)  
**Fecha de verificación:** `2026-12-12`  
**Estación base verificada:** Lenovo ThinkPad T495 · AMD Ryzen 5 PRO 3500U (4c/8t) · 16 GB RAM física (13.59 GB útiles, 4.22 GB libres en operación) · Windows 10 Pro 22H2 (Build `19045.6466`)

> **Principio rector:** Cero gastos adicionales, cero credenciales expuestas, cero orquestadores duplicados, reutilización de herramientas oficiales/maduras (`pmoa/agent_mailbox.py`, Antigravity Plugins/Automations, MCP oficiales) y respeto estricto a `AGENTS.md`.

---

## 1. Cuotas y Condiciones de Uso Verificadas (Google AI Pro)

Fuentes oficiales verificadas el `2026-12-12`:
- `https://antigravity.google/docs/plans.md`
- `https://antigravity.google/docs/cli/credits.md`
- `https://antigravity.google/terms/`

### Cobertura y límites
- **Suscripción activa:** Google AI Pro personal (autenticación unificada entre Antigravity App `hub-2.40.0` y Antigravity CLI `1.5.30`).
- **Incluye sin costo extra:** Antigravity App, Antigravity CLI (`agy`), Scheduled Automations (sidecars), Plugins, MCP, y los pools de modelos **Gemini 4 Neon / Carbon / Hydrogen**, **Orchestrator (Neon / Carbon / Argon)** y **Claude Opus 5.5 / Sonnet 5.5**.
- **Mecánica de cuota:** Medición dinámica por trabajo realizado (*work-done metering*), con recarga rodante cada **5 horas** hasta el límite **semanal**.
- **Protección contra cargos adicionales (OBLIGATORIA):**
  - En Antigravity CLI (`~/.gemini/antigravity-cli/settings.json`): `"useG1Credits": false` (aplicado y verificado).
  - En Antigravity App (`Settings > Models`): **AI Credit Overages = Never** (confirmación manual en UI).
  - **No configurar** `GEMINI_API_KEY` (BYOK factura contra Gemini Developer API). Verificado: `GEMINI_API_KEY` y `GOOGLE_API_KEY` no están definidas.
- **Condiciones de uso (Terms of Service):**
  - **Permitido expresamente:** Ejecutar el runtime oficial sin modificar mediante CLI en modo headless (`agy -p`), ACP (`agy acp`), Automations, Plugins, Rules, Skills, Hooks y servidores MCP.
  - **Prohibido:** Extraer tokens OAuth para software de terceros, usar el harness como proxy crudo de inferencia para loops externos o compartir/revender la suscripción.

---

## 2. Optimización de Plataforma Antigravity

### Versiones e inventario local verificado
| Componente | Estado | Versión / Ubicación |
|---|---|---|
| Antigravity App | Instalado y autenticado | `hub-2.40.0` (`%LOCALAPPDATA%\Programs\Antigravity`) |
| Antigravity CLI (`agy`) | Instalado, en PATH de usuario, verificado headless | `1.5.30` (`%LOCALAPPDATA%\agy\bin\agy.exe`) |
| Git + Credential Manager | Operativo (`CarlosVergaraChile`) | `2.55.0.windows.5` |
| GitHub CLI (`gh`) | Instalado vía `winget` (`GitHub.cli`, MIT) | `2.106.1` (`gh auth login` opcional si se desea usar aparte de Git/API) |
| Python / Node.js / npm | Operativos | Python `3.12.10`, Node `v24.19.0`, npm `11.17.0` |
| Google Cloud SDK (`gcloud`) | Instalado | `%LOCALAPPDATA%\Google\Cloud SDK\...` |
| VS Code (`code`) | Instalado | `code.cmd` |
| WSL | Habilitado (WSL2 predeterminado) | Sin distribución Linux instalada aún |
| Ollama | Instalado y activo solo en `127.0.0.1:11434` | `0.40.22` (`qwen3:4b`, `qwen2.5:1.5b`) |
| Docker / psql / n8n / pwsh | No instalados | No requeridos en esta fase |

### Evaluación del Sandbox local y modo `Auto`
- **Hallazgo verificable (`sandbox.md`):** El Terminal Sandbox nativo de Windows (AppContainer + Process Security Environments) exige **Windows 11 24H2 o posterior con actualización de agosto 2026+**.
- **Realidad del equipo:** Windows 10 Pro 22H2 (`19045.6466`) **no soporta el sandbox nativo de Windows**. Por diseño de Antigravity (`v1.4.4+` / `v2.26.0+`), el modo `Auto` no se habilita sin sandbox en Windows 10 y revierte de forma segura a `Request Review`.
- **Política aplicada:** **NO activar `Turbo` local** sin aislamiento efectivo. En Windows 10 se combina `Request Review` + reglas persistentes granulares `allow` / `ask` / `deny` (precedencia estricta `Deny > Ask > Allow`).
- **Alternativas oficiales para habilitar `Auto` + Sandbox con aislamiento real:**
  1. Instalar una distribución Linux en WSL2 (`wsl --install -d Ubuntu`) y ejecutar `agy` dentro de WSL2 (donde los *Linux kernel namespaces* habilitan sandbox + `auto` nativamente).
  2. Actualizar el sistema operativo a Windows 11 24H2+ (agosto 2026+).

### Políticas y configuraciones persistentes aplicadas directamente
1. **Reglas globales (`~/.gemini/AGENTS.md`):** Autonomía operativa permanente para operaciones ordinarias seguras en proyectos COIPO confirmados, compuertas estrictas de aprobación humana (gastos, borrados, cambios irreversibles, despliegues no autorizados, credenciales, comunicaciones externas), exclusión estricta de Carlos Solar y propiedad incierta, política adaptativa de modelos y disciplina de notificaciones.
2. **Plugin nativo COIPO (`~/.gemini/config/plugins/coipo/`):**
   - Registrado y verificado en vivo en Antigravity App (`GetAllPlugins`: `coipo`, `disabled=False`, `isGlobal=True`) y Antigravity CLI (`agy plugin list`: `coipo (enabled, 1.0.0)`).
   - Componentes: `rules/AGENTS.md` (siempre activo) + `skills/coipo-mailbox/SKILL.md` (procedimiento `coipo-mailbox-v1` reutilizando `pmoa/agent_mailbox.py`).
3. **Configuración persistente Antigravity CLI (`~/.gemini/antigravity-cli/settings.json`):**
   - `useG1Credits: false`, `agentMode: "auto"`, `model: "Orchestrator (Neon)"`, `queuedMessages: "send-immediately"`, `pickerGrouping: "grouped"`, `notifications: "on"`, `hideActiveItems: false`, `usageIndicators: ["context", "quota", "reset"]`.
   - Permisos granulares `allow` / `ask` / `deny` con `regex:` para Windows (bloqueando `rm -rf`, `git push --force`, `git reset --hard`, `.ssh`, `.aws`, `oauth_creds.json` y `playwright/browser_run_code_unsafe`).
4. **Automatizaciones programadas nativas (creadas y listas para activación manual en Dashboard):**
   - **`COIPO Mailbox Coordinator`** (`coipo-mailbox-coordinator`): `CRON_TZ=America/Santiago 0 9,12,15,18,21 * * *`, `--reuse-conversation` — recepción/distribución `coipo-mailbox-v1`, seguimiento de trabajos activos, recuperación, antiduplicación y verificación de pruebas.
   - **`COIPO Daily Playbook & Quota Review`** (`coipo-daily-review`): `CRON_TZ=America/Santiago 30 21 * * *`, `--reuse-conversation` — revisión diaria de cuotas, recursos locales, tareas interrumpidas y actualización del Playbook por PR solo si existen cambios materiales.

### Matriz adaptativa de modelos (Google AI Pro + ecosistema COIPO)
| Uso operativo | Modelo / Agente | Motivo |
|---|---|---|
| Coordinación compleja y tareas multiarchivo | **Orchestrator (Neon / Carbon)** | Planner superior + ejecutor rápido en el mismo turno; menor consumo que planner puro |
| Análisis profundo, investigación y desarrollo | **Gemini 4 Neon / Carbon** | Cuota compartida Gemini, ventana 512K |
| Arquitectura, código crítico y revisión de seguridad/PR | **Claude Opus 5.5 / Sonnet 5.5** | Pool independiente de cuota; precisión crítica |
| Operaciones rutinarias, pruebas, documentación | **Gemini 4 Hydrogen** | Bajo consumo de cuota 5h/semanal |
| Validación independiente GPT | **ChatGPT / Codex vía `coipo-mailbox-v1`** | GPT no está en el catálogo nativo de Google AI Pro en Antigravity |
| Preclasificación / extracción JSON local acotada | **Ollama `qwen3:4b` + validadores deterministas** | Costo cero, `127.0.0.1:11434`, nunca decisiones críticas |

### Atajos útiles de mayor impacto
- **Antigravity App:** `Ctrl + ,` (Settings), `Cmd/Ctrl + Shift + P` (comandos), `/` (slash commands), `@` (menciones de archivos/reglas/MCP).
- **Antigravity CLI (`agy`):** `Shift + Tab` (cambiar modo), `Alt + M` (alternar *Send Immediately* vs *Queue* por mensaje), `Ctrl + O` (expandir/colapsar tool call), `Ctrl + F` (agrupar `/resume` por workspace), `Ctrl + G` (editor externo), `/usage` (cuota), `/model` (modelo/Orchestrator), `/mcp` (gestor MCP), `/permissions` (permisos).

---

## 3. Registro de Servidores MCP y Plugins Oficiales

| Servicio | Mecanismo recomendado | Estado | Costo | Herramientas exactas / Prueba real | Política de permisos |
|---|---|---|---|---|---|
| **Context7** | MCP stdio (`npx -y @upstash/context7-mcp` v4.9.9, MIT) en `mcp_config.json` (sin duplicar plugin Marketplace) | **Instalado y probado** | Gratis (sin API key) | 2 tools (`eager: true`): `resolve-library-id`, `query-docs`. Prueba real `resolve-library-id("playwright")` -> OK (`/microsoft/playwright-mcp`, 785 snippets) | `allow`: ambas (solo lectura) |
| **Playwright** | MCP stdio (`npx -y @playwright/mcp --headless` v0.0.87, Apache-2.0) en `mcp_config.json` | **Instalado, endurecido y probado** | Gratis (sin API key) | 25 tools (`browser_navigate`, `browser_snapshot`, `browser_take_screenshot`, `browser_console_messages`, `browser_network_requests`, `browser_click`, `browser_fill_form`, etc.; **`browser_run_code_unsafe` deshabilitada**). Prueba real `browser_navigate` -> OK (`isError=False`) | `allow`: navegación/inspección solo lectura; `ask`: click/type/fill/upload/evaluate/dialog; `deny` + `disabledTools`: `browser_run_code_unsafe` |
| **GitHub** | MCP remoto oficial Streamable HTTP (`https://api.githubcopilot.com/mcp/`, OAuth sin PAT plano) + `git` Credential Manager + `gh 2.106.1` | **Registrado (OAuth pendiente en UI) + Git/API operativo** | Gratis | Git/API probado en vivo en `#121` (`#issuecomment-7655998035`). MCP remoto espera clic de autenticación OAuth en `/mcp` o Customizations | `allow`: lectura, ramas, issues, PRs; `ask`: merge/delete/secrets/push a `main` |
| **Google Drive** | Plugin oficial Marketplace `antigravity-plugins-official/plugin/gdrive` | **Disponible (instalación 1-clic en tarjeta)** | Gratis (cuenta Google) | OAuth nativo Antigravity (sin claves manuales) | Lectura/gestión autorizada; borrados/compartir externo en `ask` |
| **Gmail** | Plugin oficial Marketplace `antigravity-plugins-official/plugin/gmail` | **Disponible (instalación 1-clic en tarjeta)** | Gratis (cuenta Google) | OAuth nativo Antigravity | Lectura/borradores permitidos; **envío externo siempre en aprobación humana** |
| **Google Calendar** | Plugin oficial Marketplace `antigravity-plugins-official/plugin/gcalendar` | **Disponible (instalación 1-clic en tarjeta)** | Gratis (cuenta Google) | OAuth nativo Antigravity | Consulta libre; invitaciones externas con revisión |
| **Google Cloud** | Plugin oficial Marketplace `antigravity-plugins-official/plugin/google-cloud-developer` + `gcloud` local | **Disponible (1-clic) + `gcloud` instalado** | Gratis (sin activar facturación) | Incluye Google Developer Knowledge MCP y validación de comandos `gcloud` | Comandos `gcloud` en `ask` para evitar cargos/despliegues no autorizados |
| **Hostinger** | Workflows GitHub Actions existentes (`workflow_dispatch` con secretos en GitHub) | **Diferido (no instalar MCP local)** | Gratis | Sin tokens locales; producción protegida en `pmoa-jarvis-deploy.yml` y `visual-203-hostinger.yml` | Aprobación humana obligatoria para cualquier publicación |
| **n8n** | Plugin oficial `antigravity-plugins-partners/plugin/n8n-skills` | **Diferido (sin instancia local/activa)** | Gratis | No instalar hasta contar con instancia n8n operativa | On-demand |
| **PostgreSQL** | `@modelcontextprotocol/server-postgres` (solo lectura) o `antigravity-plugins-partners/plugin/supabase` | **Diferido (sin BD local activa)** | Gratis | `psql` y `docker` no están instalados; sin BD COIPO activa | On-demand |

---

## 4. Evaluación Empírica de Ollama Local y Herramientas Deterministas (Lenovo T495)

### Seguridad y límites de recursos verificados
- **Enlace de red:** `127.0.0.1:11434` (PID 4068, `OLLAMA_HOST` vacío). **Confirmado no expuesto a LAN ni a Internet.**
- **Presupuesto seguro de hardware (13.59 GB RAM útil / 4.22 GB libres):**
  - Límite operativo: `num_ctx=2048`, `num_thread=4`, `num_predict=200`, `keep_alive="2m"`.
  - Techo de modelo simultáneo con Antigravity App: `<= 4B` cuantizado `Q4_K_M` (`<= 3.0 GB` RAM cargada). Modelos `7B–14B` o contextos `32k–64k` inducen swap y caen a `< 2 tok/s` en CPU Ryzen 5 PRO 3500U.

### Resultados reales del benchmark COIPO (`pmoa/evidence/issue-121/ollama-benchmark.json`)
| Ejecutor / Modelo | RAM cargada | Velocidad media | Tiempo (4 casos) | JSON válido (`format` schema) | Cumplimiento COIPO | Hallazgo crítico |
|---|---:|---:|---:|---:|---:|---|
| **Validadores deterministas Python** (`ast` math + `pmoa.agent_mailbox` + reglas) | ~0 GB | Instantáneo | `< 0.01 s` | **7/7 (100%)** | **7/7 (100%)** | Cero alucinación; bloquea Carlos Solar y escala producción/PR |
| **`qwen3:4b`** (Q4_K_M, `think=false`, `num_ctx=2048`) | **2.68 GB** | **4.87 tok/s** | `74.58 s` | **4/4 (100%)** | **3/4 (75%)** | Falló antiduplicación sobre PR #119 de Codex (`duplicate_risk: false`) |
| **`qwen2.5:1.5b`** (Q4_K_M, `num_ctx=2048`) | **1.04 GB** | **14.07 tok/s** | `25.38 s` | **4/4 (100%)** | **2/4 (50%)** | Devolvió `reason: ""` vacío y falló antiduplicación sobre PR #119 |

### Política operativa Ollama + Determinismo
1. **Cálculos, validación JSON y clasificación de riesgo/propiedad:** siempre en herramientas deterministas (`ast` aritmético seguro, `pmoa.agent_mailbox.envelope`/`parse_issue`, reglas de escalamiento), **nunca** delegados a modelos pequeños.
2. **Modelo local recomendado en T495:** `qwen3:4b` (con `format` JSON Schema y `think=false`) solo para extracción/redacción rutinaria acotada, precedido y validado por reglas deterministas. `qwen2.5:1.5b` solo bajo presión extrema de RAM.
3. **Derivación obligatoria a modelos superiores (Antigravity Neon/Carbon/Claude/Codex):** cualquier tarea de arquitectura, seguridad, revisión de PR, antiduplicación entre agentes, producción o análisis complejo.

### Evaluación de OpenCode y Hermes Agent (política Lean)
| Herramienta | Licencia / Madurez | Integración Ollama | Evaluación en T495 (13.59 GB RAM útil / 4.22 GB libres) | Decisión COIPO |
|---|---|---|---|---|
| **OpenCode** (`anomalyco/opencode`) | MIT · Muy maduro (>230k stars, Windows + WSL2) | Nativa (`localhost:11434`) | Exige contexto `32k–64k` tokens en Ollama para tool-calling estable, excediendo la RAM libre del T495; duplica capacidades de **Antigravity CLI (`agy 1.5.30`)** y **Codex CLI** ya instalados | **Diferir / No instalar** en T495 |
| **Hermes Agent** (`NousResearch/hermes-agent`) | MIT · Activo (memoria + gateway multiplataforma) | Nativa | Exige `64k+` contexto para bucles de memoria/herramientas e introduce un segundo orquestador/gateway que duplica `pmoa/agent_mailbox.py` + Antigravity Automations | **No instalar** (viola directriz de no duplicar orquestador) |

---

## 5. Coordinación Operativa y Cartera Paralela (#117, #120, #121, #122)

### Distribución sin duplicación
- **Codex (`#117` y `#120`):** conserva autoría de PR #119 (`codex/117-jarvis`), PR #31 (`healtheye-lab`) y PR #1 (`QxFlow`). Antigravity no reescribe esas ramas; ejecuta revisión independiente, pruebas locales y desbloqueo documental/operativo.
- **Perplexity (`#122`):** investigación web nativa confirmada (`accepted` + `completed` verificados por ChatGPT).
- **ChatGPT:** dirección estratégica, validación cruzada y validación independiente GPT.
- **Antigravity / Gemini (`#121`):** coordinación operativa local permanente, Antigravity CLI + Plugins + Automations, revisión técnica de PRs, mantenimiento del COIPO Playbook y frentes de cartera independientes sin solaparse con Codex.

### Estado verificado de PRs y frentes prioritarios
1. **`coipo-auto` PR #119 (`codex/117-jarvis` -> `main`):** Revisión técnica completa + 30/30 tests Python y `node --check jarvis/app.js` OK. Veredicto: **Listo para revisión/aprobación humana con salvedades concretas** (ver `pmoa/evidence/issue-121/pr119-review.md`): confirmar `JARVIS_SIGNING_SECRET` persistente en Cloud Run (`--max-instances 2`) y autorización explícita porque el merge dispara despliegues automáticos a Hostinger y Cloud Run.
2. **PRs antiguos de automejora JARVIS (`#84, #81, #69, #68, #66`):** Candidatos a cierre/archivo bajo la directriz de congelar desarrollo redundante de JARVIS (requiere decisión humana para no eliminar trabajo sin autorización).
3. **`healtheye-lab` PR #31 (`feat/30-visual-20.3` -> `main`):** Causa raíz de por qué CI no se ejecutó en el PR: `.github/workflows/visual-release-check.yml` solo escucha `push` a `feat/healtheye-v20.2-live-twin` (no `pull_request`). Además, `.github/workflows/visual-203-hostinger.yml` exige `github.ref == 'refs/heads/main'` y `github.actor == 'CarlosVergaraChile'` con `inputs.publish=false` (verificación y respaldo) antes de `publish=true`. **Ruta de desbloqueo reversible:** revisión/fusión humana del PR #31 a `main` -> ejecutar `workflow_dispatch` con `publish=false` (solo verificación y respaldo de `/healtheye-visual/`, sin tocar `/healtheye/` original) -> si pasa, autorizar `publish=true`.
4. **`QxFlow` PR #1 (`REM20`):** Diff limpio (+19/-6 en `src/engine/rem20Engine.ts`, 5/5 pruebas sintéticas con SHA-256 en `pmoa/evidence/issue-117/`). Listo para revisión y fusión humana.
5. **Cartera confirmada `#120` (excluyendo estrictamente Carlos Solar y propiedad incierta):** Proyectos confirmados priorizables por valor comercial en ramas aisladas: `QxFlow`, `healtheye-lab`, `ingenieriadegestion-web`, `AquaEye`, `radar-arbitraje-chile`, `gl-strategic-engine`, `trading_dashboard`, `idiem-decision-intelligence`.

---

## 6. Matriz de Ajustes Manuales Exclusivos del Usuario (Antigravity App UI)

Por seguridad y diseño oficial de Antigravity (que protege `config.json` y deshabilita mutaciones desde subprocesos), solo los siguientes ajustes requieren clic manual de Carlos:
1. **Settings > General > Interface Layout:** seleccionar **Software Engineering**.
2. **Settings > General > Global Permissions > Permission Preset:** mantener **Request Review** en Windows 10 (NO activar Turbo sin sandbox) y agregar reglas `Allow` / `Ask` / `Deny` equivalentes a las ya aplicadas en `~/.gemini/antigravity-cli/settings.json`.
3. **Settings > General > Permissions > Remote:** confirmar **Default** para operaciones remotas.
4. **Settings > General > Conversations:** activar **Send Immediately** para mensajes adicionales en la App (ya activado en CLI).
5. **Settings > Models:** confirmar **AI Credit Overages = Never**, y configurar **Orchestrator Settings** (Planner: `Gemini 4 Neon` o `Claude Opus 5.5`; Executor: `Gemini 4 Hydrogen`).
6. **Settings > Notifications & App Settings:** habilitar notificaciones de resultados/bloqueos, y activar *Keep computer awake* / *Run in background* si se desea ejecución continua de Automations.
7. **Automations Dashboard:** habilitar **`COIPO Mailbox Coordinator`** y **`COIPO Daily Playbook & Quota Review`**.
8. **Customizations > MCP Servers / Marketplace:** hacer clic en **Authenticate** para `github` (OAuth oficial sin PAT), e instalar desde las tarjetas oficiales los plugins **Google Drive**, **Google Cloud Developer**, **Gmail** y **Google Calendar** según necesidad.
9. **Projects:** registrar carpetas locales confirmadas (`coipo-auto`, `healtheye-lab`, `trading_dashboard`, `gl-strategic`) en proyectos separados.
