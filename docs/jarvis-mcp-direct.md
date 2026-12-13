# JARVIS Direct MCP Bridge (ChatGPT <-> Cloud Run <-> Lenovo Worker)

Conexión directa y autenticada entre **ChatGPT**, **JARVIS en Cloud Run** y el **Lenovo local** mediante **MCP (Streamable HTTP)** y un worker **100% saliente**, sin depender de la aplicación Antigravity ni de GitHub como intermediarios, sin abrir puertos en el Lenovo y dentro del nivel gratuito (*Always Free*) de Google Cloud.

## 1. Endpoints desplegados en Cloud Run

- **Servicio:** `jarvis-backend` (`lithe-catbird-498815-t0`, `us-central1`)
- **Endpoint MCP (Streamable HTTP, JSON-RPC 2.0):**
  `https://jarvis-backend-3x2dlbf2pa-uc.a.run.app/mcp`
- **Discovery OAuth 2.1 / Metadata:**
  - `https://jarvis-backend-3x2dlbf2pa-uc.a.run.app/.well-known/oauth-protected-resource`
  - `https://jarvis-backend-3x2dlbf2pa-uc.a.run.app/.well-known/oauth-authorization-server`
  - `https://jarvis-backend-3x2dlbf2pa-uc.a.run.app/.well-known/openid-configuration`
- **Registro dinámico (RFC 7591 DCR + CIMD):** `POST /oauth/register`
- **Autorización PKCE `S256`:** `GET/POST /oauth/authorize`
- **Intercambio / Refresh Token:** `POST /oauth/token`

## 2. Autenticación y separación de privilegios

1. **OAuth 2.1 + PKCE `S256` (recomendado para ChatGPT Connectors / Apps):**
   - En ChatGPT: *Settings -> Connectors / Apps -> Create / Add Custom MCP Connector*.
   - **MCP Server URL:** `https://jarvis-backend-3x2dlbf2pa-uc.a.run.app/mcp`
   - **Authentication:** `OAuth` (ChatGPT descubre automáticamente `.well-known/*`, registra cliente por DCR/CIMD y abre `/oauth/authorize`).
   - En la pantalla HTTPS de autorización de JARVIS, ingresar la clave existente `JARVIS_ACCESS_TOKEN`.
2. **Bearer directo (clientes API / pruebas / Codex):**
   - `Authorization: Bearer <token>` con `JARVIS_MCP_TOKEN` almacenado localmente en `%LOCALAPPDATA%\COIPO\jarvis_mcp_client.env` (con ACL restringida al usuario) o token OAuth emitido `mcp_at.*`.
3. **Aislamiento del worker saliente:**
   - El worker del Lenovo utiliza exclusivamente `JARVIS_WORKER_TOKEN` sobre `POST /api/worker/{heartbeat,poll,result}`.
   - `/mcp` rechaza explícitamente `JARVIS_WORKER_TOKEN` (`401`), y `/api/worker/*` rechaza tokens MCP/OAuth (`401`).

## 3. Herramientas MCP expuestas

- `jarvis_status`: estado de JARVIS Cloud Run, trabajadores en línea, tareas y memoria.
- `jarvis_list_workers`: workers locales conectados, ejecutores activos y edad del heartbeat.
- `jarvis_dispatch_task`: encola y opcionalmente espera (`wait_seconds <= 25s`) ejecución en Lenovo (`auto`, `system_info`, `ollama`, `codex`, `gemini`, `claude`, `repo_readonly`).
- `jarvis_get_task` / `jarvis_list_tasks`: seguimiento asíncrono, salidas y `result_sha256`.
- `jarvis_memory_read` / `jarvis_memory_add`: lectura y registro en memoria persistente de JARVIS.
- `search` / `fetch`: herramientas compatibles con ChatGPT Connectors sobre tareas, workers y memoria.

## 4. Worker saliente persistente en Lenovo (`COIPO-Jarvis-Worker`)

- **Módulo:** `pmoa/jarvis_local_worker.py`
- **Tarea programada de Windows:** `COIPO-Jarvis-Worker` (`pythonw.exe -m pmoa.jarvis_local_worker` con disparador al iniciar sesión + vigilancia cada `10 min` con `MultipleInstances: IgnoreNew`, reinicio automático tras fallo, sin impedir suspensión y con **0 puertos TCP en escucha**).
- **Resiliencia y watchdog:** *keepalive* en segundo plano cada `30s` durante tareas largas (con extensión de lease en `McpGateway`), *backoff* exponencial ante fallos de red (`2s`..`45s`), watchdog (`300s`), rotación de log (`5 MiB`), y clasificación estricta como `failed` ante salida vacía o permiso denegado (`agy_no_output_or_permission_denied` / `codex_empty_output`).
- **Concurrencia acotada (hasta 2 slots + guarda de RAM):** `MultiSlotWorkerPool` ejecuta hasta `2` slots (`--slots 2`, identidades `*-slot-1` y `*-slot-2`) con poll, heartbeat y lease exclusivos por slot (`slot_busy`, `worker_mismatch` y `dedup_key` en `jarvis_dispatch_task`). El segundo slot aplica guarda *fail-closed* exigiendo al menos `2048 MiB` de RAM física libre (`--min-free-ram-mb`, reportando `memory_guarded` sin hacer poll bajo presión de memoria).
- **Polling adaptativo:** cada `15s` en reposo y ráfaga de `2s` durante `90s` tras actividad.
- **Estado durable en Cloud Run ($0):** `pmoa/jarvis_mcp.py` (`RelayStore`) guarda el estado en `gs://run-sources-lithe-catbird-498815-t0-us-central1/jarvis-mcp-relay/state.json` con caché en RAM (120s en polls ociosos), fusión prioritaria de heartbeats en RAM (`_merge_live_heartbeats`, evita sobreescribir señal viva con snapshots previos de GCS), checkpoint cada `1800s` y *write-through* inmediato en mutaciones de tareas, clientes OAuth y deduplicación Telegram.
- **Seguridad de subprocesos:** `sanitized_subprocess_env()` elimina tokens de JARVIS, tokens de Telegram y API keys pagas antes de invocar CLIs locales; `repo_readonly` valida contra lista blanca estricta sin shell.

## 5. Integración Telegram institucional (`COIPO_JARVIS_bot`)

- **Módulo:** `pmoa/jarvis_telegram.py` (`POST /api/telegram/webhook`), con **JARVIS como único consumidor**.
- **Controles:** cabecera `X-Telegram-Bot-Api-Secret-Token` (`JARVIS_TELEGRAM_WEBHOOK_SECRET`), política *fail-closed* con *allowlist* estricta (`JARVIS_TELEGRAM_ALLOWED_USER_IDS` / `JARVIS_TELEGRAM_ALLOWED_CHAT_IDS`) y deduplicación persistente por `update_id` en `RelayStore`.
- **Gestión segura de credenciales:** `pmoa/scripts/sync_telegram_secret.py` transfiere tokens desde Drive privado (`--drive-file-id`) o entrada oculta (`--prompt` / `--stdin`) directo a **Google Cloud Secret Manager** (`lithe-catbird-498815-t0`: `jarvis-telegram-bot-token`, `jarvis-telegram-webhook-secret`), validando `getMe` sin imprimir el token ni guardarlo en repositorio o logs.
- **Nota de despliegue:** activación del webhook en Cloud Run sujeta a aprobación humana explícita y configuración de IDs en `JARVIS_TELEGRAM_ALLOWED_USER_IDS`.
