# Evidencia Issue #121 — Integración Operativa Permanente de Antigravity en COIPO

- **Issue:** `CarlosVergaraChile/coipo-auto#121`
- **Protocolo:** `coipo-mailbox-v1` (`request_id: gemini-operational-20261212`)
- **Fecha:** `2026-12-12`
- **Base `main` verificada:** `8d6635392214e42619d1a4d190d529e1d20ce9d3`
- **Acuse `accepted` publicado vía `pmoa.agent_mailbox.Mailbox`:** `#issuecomment-7655998035`

## 1. Verificación de Cuotas, Términos y Cero Gastos Adicionales
- Documentación oficial consultada: `antigravity.google/docs/plans.md`, `docs/cli/credits.md`, `docs/sandbox.md`, `docs/permissions.md`, `docs/mcp.md`, `docs/models.md`, `terms/`.
- `GEMINI_API_KEY` y `GOOGLE_API_KEY`: no configuradas (`False`).
- `~/.gemini/antigravity-cli/settings.json`: `"useG1Credits": false` confirmado.
- Términos de Servicio confirman explícitamente la licitud de ejecutar el harness oficial sin modificar mediante CLI headless (`agy -p`), ACP, Plugins, Rules, Skills, Hooks y MCP sobre la suscripción personal Google AI Pro.

## 2. Instalación y Pruebas Reales de Antigravity CLI y Entorno Local
- Instalador oficial ejecutado: `irm https://antigravity.google/cli/install.ps1 | iex`.
- Binario verificado: `C:\Users\LENOVO T495\AppData\Local\agy\bin\agy.exe` — versión **`1.5.30`** (en PATH de usuario).
- Autenticación unificada Google AI Pro verificada sin login adicional ni API keys:
  - `agy models`: listó `gemini-4-neon-*`, `gemini-4-carbon-*`, `gemini-4-hydrogen-*`, `gemini-pro-orchestrator-*`, `claude-opus-5-5-*`, `claude-sonnet-5-5-*`.
  - Prueba headless 1: `agy -p "Reply with exactly: COIPO_AGY_CLI_OK"` -> `COIPO_AGY_CLI_OK` (`EXIT=0`).
  - Prueba headless 2 (con reglas globales + plugin `coipo`): `agy -p "Confirm COIPO global policy loaded by replying ONLY: POLICY_OK"` -> `POLICY_OK` (`EXIT=0`).
  - Prueba headless 3 (con `settings.json` endurecido + `mcp_config.json`): `agy -p "Reply ONLY: CONFIG_VERIFIED"` -> `CONFIG_VERIFIED` (`EXIT=0`).
- GitHub CLI oficial (`GitHub.cli` MIT): instalado vía `winget`, verificado **`gh version 2.106.1`**.
- Sistema operativo verificado: **Windows 10 Pro 22H2 (`19045.6466`)** — sin Terminal Sandbox nativo (exige Windows 11 24H2 + actualización ago-2026); `Turbo` local deshabilitado por política de seguridad.

## 3. Plugin Nativo, Reglas Globales y Automatizaciones
- Reglas globales persistentes: `~/.gemini/AGENTS.md`.
- Plugin nativo `coipo`: `~/.gemini/config/plugins/coipo/` (`plugin.json`, `rules/AGENTS.md`, `skills/coipo-mailbox/SKILL.md`).
  - Verificado en Antigravity App (`GetAllPlugins`: `coipo`, `disabled=False`, `isGlobal=True`, `skills=coipo-mailbox`).
  - Verificado en Antigravity CLI (`agy plugin list`: `coipo (enabled, 1.0.0)`, 1 skill, 1 rule).
- Automatizaciones nativas creadas (pendientes de habilitación humana en Automations Dashboard):
  - `COIPO Mailbox Coordinator` (`coipo-mailbox-coordinator`, `CRON_TZ=America/Santiago 0 9,12,15,18,21 * * *`, `--reuse-conversation`).
  - `COIPO Daily Playbook & Quota Review` (`coipo-daily-review`, `CRON_TZ=America/Santiago 30 21 * * *`, `--reuse-conversation`).

## 4. Pruebas Reales de Servidores MCP
- `context7` (`@upstash/context7-mcp` v4.9.9, MIT): 2 herramientas exactas (`resolve-library-id`, `query-docs`, `eager: true`). Llamada real JSON-RPC `resolve-library-id("playwright")` -> `isError=False`, devolvió `/microsoft/playwright-mcp` (785 snippets).
- `playwright` (`@playwright/mcp` v0.0.87, Apache-2.0, `--headless`): 25 herramientas descubiertas; `browser_run_code_unsafe` deshabilitada (`disabledTools` + `deny`). Llamada real `browser_navigate` -> `isError=False`, snapshot DOM verificado.
- `github` (`https://api.githubcopilot.com/mcp/`, HTTP Streamable OAuth sin PAT plano): registrado en `mcp_config.json` y verificado en `agy mcp list` (pendiente clic OAuth del usuario). Comunicación GitHub operativa hoy mediante `git` Credential Manager + `pmoa.agent_mailbox`.

## 5. Benchmark Local Ollama y Validadores Deterministas (Lenovo T495)
- Ollama `0.40.22` verificado ligado únicamente a `127.0.0.1:11434` (no expuesto a Internet).
- Hardware verificado: AMD Ryzen 5 PRO 3500U (4c/8t), 13.59 GB RAM útil (4.22 GB libres).
- Validadores deterministas (`ast` math + `pmoa.agent_mailbox` + reglas de escalamiento/propiedad): **7/7 (100%)**.
- `qwen3:4b` (Q4_K_M, `think=false`, `num_ctx=2048`, `num_thread=4`, `keep_alive=2m`): 2.68 GB RAM, 4.87 tok/s, JSON 4/4 (100%), COIPO 3/4 (75% — falló detección de duplicación sobre PR #119).
- `qwen2.5:1.5b` (Q4_K_M, `num_ctx=2048`, `num_thread=4`, `keep_alive=2m`): 1.04 GB RAM, 14.07 tok/s, JSON 4/4 (100%), COIPO 2/4 (50%).
- Evidencia JSON completa en `pmoa/evidence/issue-121/ollama-benchmark.json`.
