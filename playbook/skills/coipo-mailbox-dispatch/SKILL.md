---
name: coipo-mailbox-dispatch
description: >-
  Use this skill when inspecting, accepting, deduplicating, or reporting COIPO
  tasks over GitHub Issues (`coipo-mailbox-v1`) using `pmoa/agent_mailbox.py`
  and `pmoa/jarvis_mailbox_worker.py` without duplicating work across agents or
  creating new orchestrators.
---

# COIPO Mailbox Dispatch (`coipo-mailbox-v1`)

Procedimiento operativo portable para coordinar encargos entre agentes autorizados (`gemini`, `codex`, `chatgpt`, `perplexity`, `jarvis`) usando exclusivamente el protocolo `coipo-mailbox-v1` implementado en `pmoa/agent_mailbox.py`.

## Prerequisitos y guardrails

- Repositorio o `git worktree` sincronizado con `origin/main` (nunca modificar `main` directamente).
- Autenticación GitHub existente (Git Credential Manager local o token en entorno autorizado). **Nunca** imprimir, registrar en evidencia ni versionar tokens o secretos.
- **Cero gasto adicional:** no activar `GEMINI_API_KEY`, AI Credit Overages ni nuevos servicios pagos.
- **Cero duplicación:** reutilizar `pmoa.agent_mailbox.Mailbox` y `pmoa.jarvis_mailbox_worker.Worker`; prohibido crear otro orquestador o sistema de colas paralelo.

## Contrato del protocolo (`pmoa/agent_mailbox.py`)

1. **Formato del encargo (Issue):**
   - Título exacto: `[COIPO mailbox] <recipient>` (constante `PREFIX = "[COIPO mailbox] "`).
   - Autor requerido en `parse_issue()`: propietario configurado del repositorio (`CarlosVergaraChile`).
   - Cuerpo JSON válido con `protocol: "coipo-mailbox-v1"`, `recipient`, `sender` y `task` (cadenas no vacías de hasta 5000 caracteres), más campos opcionales `operation` y `request_id` (patrón `^[A-Za-z0-9_-]{1,64}$`).
2. **Estados de reporte permitidos (`STATUSES`):**
   - `accepted` · `blocked` · `completed`.
3. **Clave idempotente y huella (`pmoa/jarvis_mailbox_worker.py`):**
   - `request_key(number, body)` genera `request:<request_id>` si existe `request_id`, o `issue:<number>` en caso contrario.
   - `fingerprint(body)` calcula el SHA-256 sobre `{"sender", "recipient", "operation", "task"}` para detectar colisiones de `request_id` (`request_id_collision`).
   - Las reservas en `CoordinationStore` usan `fence` aleatorio, `LEASE_SECONDS = 900` y `MAX_ATTEMPTS = 3`.

## Procedimiento paso a paso

1. **Sincronizar estado sin alterar `main`:**
   ```powershell
   git fetch origin
   ```
2. **Inspeccionar buzón y trabajo paralelo activo:**
   - Leer issues abiertos dirigidos al destinatario con `Mailbox.receive(recipient, owner=...)`.
   - Leer comentarios previos con `Mailbox.results(issue_number)` para comprobar si ya existe `accepted`, `blocked` o `completed` para el mismo `request_id`.
   - Revisar PRs abiertos, ramas activas (`git branch -r`) y `git worktree list` para evitar colisión con otros ejecutores (por ejemplo, Codex en `codex/*` o Gemini en `gemini/*`).
3. **Registrar aceptación (`accepted`) sin duplicar:**
   - Si no existe acuse previo para el `request_id` activo, emitir `Mailbox.report(issue_number, agent, "accepted", evidence)` (o `report_once` en contexto automatizado de `jarvis`) incluyendo `request_id`, `main_sha` y alcance asignado.
4. **Ejecutar en rama o worktree aislado:**
   - Crear o usar rama aislada (`<agent>/<issue>-<slug>`) desde `origin/main` con alcance de archivos explícito y sin solapamiento con otras tareas concurrentes.
   - Generar evidencia verificable en `pmoa/evidence/issue-<N>/` y hashes SHA-256 deterministas.
5. **Reportar cierre verificable (`completed` o `blocked`):**
   - Nunca marcar `completed` sin evidencia comprobable (archivos generados, pruebas pasadas, commit/PR o SHA-256).
   - Si falta autorización humana, credencial gratuita verificada o existe dependencia externa no resoluble, reportar `blocked` con el bloqueo concreto y accionable.
   - Nunca fusionar ni aplicar `pmoa:approved` automáticamente; el cierre humano permanece intacto.

## Verificación

- Comprobar que `parse_issue` y `envelope` aceptan los payloads emitidos y que `Mailbox.results(issue_number)` no contiene reportes duplicados para el mismo `request_id`.
- Confirmar en `git status` que la rama de trabajo contiene únicamente archivos dentro del alcance de la Issue asignada.
- Referencia verificada en ciclos reales COIPO: entrega de buzón y reservas concurrentes en `#117` (`8d66353`), despacho en paralelo `#138`/`#140` (`66db980`) y aislamiento por encargo en `#139`, `#135` y `#127`.
