# Revisión Técnica Independiente — PR #119, HealthEye PR #31 y QxFlow PR #1

**Revisor:** Antigravity / Gemini (coordinación operativa #121, sin duplicar ramas de Codex)  
**Fecha:** `2026-12-12`

## 1. `CarlosVergaraChile/coipo-auto` — PR #119 (`codex/117-jarvis` -> `main`, HEAD `507c7f9`)

### Veredicto
**Apto para revisión y aprobación humana con salvedades operativas antes de fusionar.** No se autoaprueba ni fusiona (el merge dispara despliegues productivos a Hostinger y Cloud Run).

### Verificación ejecutada localmente
- `python -m unittest pmoa/tests/test_jarvis_console.py pmoa/tests/test_jarvis_server.py pmoa/tests/test_jarvis_mailbox.py pmoa/tests/test_jarvis_coordination.py -v` -> **30/30 OK (`EXIT=0`)**.
- `node --check jarvis/app.js` -> **OK (`EXIT=0`)**.
- Nota Windows: `test_orchestrator.py` requiere `fcntl` (POSIX/Linux CI) y `test_jarvis_deploy.py` ejecuta `bash` (Ubuntu CI).

### Seguridad y alineación con directriz #117
- **Alineado con la congelación de funciones redundantes de JARVIS:** no añade nuevos paneles de chat ni llamadas LLM; `pending_query` y `mailbox_status` responden deterministamente leyendo GitHub antes de la rama Gemini.
- **Cookies y CORS/CSRF sólidos:** `__Host-jarvis` con `HttpOnly; Secure; SameSite=None; Partitioned; Max-Age=43200`; `/api/resume` y `/api/logout` exigen `POST`, origen aprobado y `application/json`; `/api/resume` rechaza `JARVIS_ACCESS_TOKEN` maestro (`allow_master=False`); resto de endpoints ignoran cookie y exigen Bearer.

### Riesgos y salvedades concretas antes del merge
1. **Despliegue automático a producción:** fusionar a `main` activa `.github/workflows/pmoa-jarvis-deploy.yml` (Hostinger) y `.github/workflows/jarvis-cloudrun-deploy.yml` (Cloud Run `--max-instances 2`). Requiere autorización humana explícita.
2. **Clave de firma persistente (`JARVIS_SIGNING_SECRET`):** confirmar que `JARVIS_SIGNING_SECRET` esté configurada en el servicio Cloud Run `jarvis-backend`; de lo contrario, el fallback aleatorio por instancia provocará `401` al reanudar sesión entre instancias o redespliegues.
3. **Observaciones menores (no bloqueantes, recomendadas en seguimiento):**
   - `jarvis/app.js`: en carga inicial sin sesión, `connect(true)` escribe `"Conectando..."` y retorna en `401/404` sin limpiar `#auth-status`; `disconnectBtn` envía `credentials: "include"` incluso cuando `baseUrl !== defaultBaseUrl()`.
   - `pmoa/jarvis_console.py`: `mailbox_status` restringe destinatarios a `("jarvis", "codex", "chatgpt", "work", "mobile")`; convendrá incluir `"gemini"` y `"perplexity"` en un seguimiento mínimo.
   - `pmoa/tests/test_jarvis_server.py`: añadir prueba directa para `POST /api/logout` y `remember=False`.
   - `pmoa/evidence/issue-117/consulta-p3.json`: `jarvis.txt` tuvo un apéndice posterior al hash registrado en `58388612`.

---

## 2. `CarlosVergaraChile/healtheye-lab` — PR #31 (`feat/30-visual-20.3` -> `main`, HEAD `398e16b`)

### Diagnóstico de bloqueo y ruta de desbloqueo reversible
- **Por qué no corrió CI en PR #31:** `.github/workflows/visual-release-check.yml` solo dispara en `push` a `feat/healtheye-v20.2-live-twin` (no incluye evento `pull_request` ni `feat/30-visual-20.3`).
- **Compuerta de publicación segura:** `.github/workflows/visual-203-hostinger.yml` exige `github.ref == 'refs/heads/main'` y `github.actor == 'CarlosVergaraChile'` con `inputs.publish` (por defecto `false`).
- **Secuencia recomendada sin tocar `/healtheye/` original:**
  1. Revisión y fusión humana de PR #31 a `main` (o probar primero `Hostinger read-only check`).
  2. Ejecutar `HealthEye Visual 20.3 Hostinger` (`workflow_dispatch`) con `publish=false` para verificar destino `/healtheye-visual/` y generar respaldo reversible.
  3. Solo tras evidencia verde de respaldo y verificación, autorizar `publish=true`.

---

## 3. `CarlosVergaraChile/QxFlow` — PR #1 (`REM20`)
- Cambio acotado y limpio en `src/engine/rem20Engine.ts` (`splitCsvRecords` + `splitCsvLine` en `detectDelimiter`, rechaza archivos con comillas sin cerrar devolviendo `[]`).
- 5/5 pruebas sintéticas con evidencia y SHA-256 en `pmoa/evidence/issue-117/rem20-multiline.txt`.
- **Veredicto:** Apto para revisión y fusión humana (sin despliegue automático).
