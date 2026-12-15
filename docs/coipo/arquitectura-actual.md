# Arquitectura actual COIPO / JARVIS — 2026-12-15

## Produccion publicada
- Frontend: https://carlosvergaradelrio.online/jarvis/ en Hostinger, estatico (app.js?v=200, sin cambios hoy).
- Backend: Cloud Run jarvis-backend, region us-central1, proyecto lithe-catbird-498815-t0.
- Ultima publicacion exitosa: run 49597582599 con commit 01e22c7 (PR #212). Incluye respuestas ejecutivas en espanol.
- main actual: 067acab (incluye PR #213 y #214). NO desplegado aun en Cloud Run.
- Nota honesta: la revision activa exacta de Cloud Run no se consulto en esta sesion; verificar con `gcloud run services describe jarvis-backend --region us-central1`.

## Automatizaciones y workflows
- Activos relevantes: jarvis-cloudrun-deploy.yml (manual con gate), pmoa-jarvis-deploy.yml (label produccion), pmoa-orchestrator.yml, jarvis-mailbox.yml, pmoa-routing-v12-tests.yml, pmoa-router.yml, coipo-maintenance.yml, pmoa-auto-merge.yml, jarvis-self-improve.yml, coipo-credential-preflight.yml, pmoa-healtheye-visual-deploy.yml (protegido, no tocar).
- Simplificados en PR #214: 14 workflows dormidos pasan a workflow_dispatch manual. Reversible volviendo a anadir push: en su bloque on:.

## Worker Lenovo
- Tarea programada: COIPO-Jarvis-Worker, estado Running.
- Proceso: PID 8500, pythonw.exe -m pmoa.jarvis_local_worker --slots 2 --min-free-ram-mb 2048.
- Directorio de trabajo: .worktrees\worker-main.
- Commit actual del worker: 218c41c (desactualizado respecto de main 067acab).
- Dos slots online, 0 puertos en escucha. Deuda tecnica: actualizar a main en ventana controlada.

## Agentes y catalogo
- Fuente unica de nombres: pmoa/agent_catalog.py (en main desde PR #213).
- DeepSeek: integrado en worker, MCP, Telegram, handle_ask y jarvis_orchestrator.ask_deepseek; INACTIVO en produccion (requiere JARVIS_ALLOW_DEEPSEEK_ASK=true y desplegar main).
- Proveedores backend vistos en /health: Gemini, Claude, OpenAI, DeepSeek configurados; Perplexity no.
- coipo_dispatcher.build_live_demo() conserva un fixture estatico con agentes y cuotas historicas; no es el registro de agentes.

## Deuda tecnica registrada
- Worker Lenovo en 218c41c vs main 067acab.
- Produccion no incluye PR #213/#214 hasta nuevo deploy autorizado.
- 3 PRs abiertos pendientes de decision humana: #196, #183, #178.
- coipo_dispatcher.py mantiene fixture de demo estatico (no catalogado) por diseno.
