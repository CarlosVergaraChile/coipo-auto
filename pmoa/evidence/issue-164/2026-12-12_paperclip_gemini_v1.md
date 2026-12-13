# 2026-12-12 · Paperclip RC1 Verification · Gemini · v1

- **Issue:** `https://github.com/CarlosVergaraChile/coipo-auto/issues/164` (`request_id: coipo-paperclip-verificacion-20261212`)
- **Rama aislada:** `gemini/paperclip-verification` (sin tocar selector `#162` ni productos `#160`, sin merge ni despliegue)
- **Antecedentes inspeccionados:** `#104` ([paperclip.md](../../evidence/issue-104/paperclip.md)), `#143` / `#146` (`pmoa/agent_heartbeat.py` integrado en `main`), `pmoa/paperclip.py`, `pmoa/jarvis_mailbox_worker.py`, `pmoa/scripts/paperclip_local.sh`, `pmoa/scripts/check_paperclip.sh`, `pmoa/scripts/paperclip_smoke.py`, `.github/workflows/paperclip-integration.yml` y `.github/workflows/paperclip-bootstrap.yml`.

## 1. Diferencia verificada entre adaptador y servidor operativo
| Capa | Implementación en `coipo-auto` | Estado en host Windows 10 | Estado en Linux / Actions |
|---|---|---|---|
| **Adaptador (`pmoa/paperclip.py`)** | Cliente HTTP JSON stdlib (`api()`, `Board`, `provision()`) apuntando a loopback `/api`; agentes registrados con `command: /usr/bin/false` y `heartbeat.enabled: false`. | Operativo y corregido en `gemini/paperclip-verification`. | Operativo en Python 3.12+. |
| **Servidor operativo (`paperclipai@2026.1207.0`)** | Daemon Node 24 + `@embedded-postgres/linux-x64` (`127.0.0.1:3100`) con `bash`/`flock`. | **No instalado / bloqueado** (`paperclipai` ausente, puerto `3100` sin respuesta, sin distro WSL2). | Workflow `paperclip-integration.yml` (`ubuntu-24.04`, `workflow_dispatch`, 0 corridas recientes). |

## 2. Fallos Paperclip detectados y corregidos (solo en `pmoa/paperclip.py` y `pmoa/jarvis_mailbox_worker.py`)
1. **Override seguro de URL loopback y bypass de proxy (`pmoa/paperclip.py`):** `_resolve_api_url()` permite `base_url` / `JARVIS_PAPERCLIP_URL` restringido estrictamente a `http://127.0.0.1` o `http://localhost` y usa `ProxyHandler({})` para evitar que variables de proxy intercepten loopback.
2. **Caída por `agent=None` o agente no pre-provisionado (`pmoa/paperclip.py`):** `Board.claim()` fallaba con `KeyError` si `record["agent"]` era `None` o un agente no incluido en `DEFAULT_AGENTS` (ej. `antigravity`). Se añadió `Board.ensure_agent()` thread-safe.
3. **Liberación ante pérdida de fence (`pmoa/paperclip.py` + `pmoa/jarvis_mailbox_worker.py`):** añadido `Board.release(issue_id)` y llamada protegida en `Worker.process()` cuando `_complete()` pierde el fence de GitHub, evitando tickets huérfanos en `in_progress`.

## 3. Pruebas ejecutadas y resultado
- **Suite ejecutada:** `pmoa/tests/test_paperclip.py` (servidor HTTP REST loopback multi-hilo con persistencia en disco, conflicto 409 entre `gemini` y `codex`, `Board.dispatch` de 2 encargos con `MailboxE2E`, persistencia tras reinicio, `HeartbeatRegistry`, `ensure_agent` y `Board.release` ante pérdida de fence) + `test_jarvis_mailbox.py` + `test_agent_heartbeat.py` + `test_autonomy_integration.py` (`py_compile` OK).
- **Límite y bloqueo restante:** La ejecución del binario upstream real `paperclipai@2026.1207.0` (`@embedded-postgres/linux-x64`) requiere Linux x64 (WSL2 o `workflow_dispatch` humano en `.github/workflows/paperclip-integration.yml` sobre `ubuntu-24.04`).
