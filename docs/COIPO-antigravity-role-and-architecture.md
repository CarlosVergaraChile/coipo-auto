# Ficha de Rol Permanente y Arquitectura — Antigravity en COIPO–JARVIS

**Issue de mandato:** [`CarlosVergaraChile/coipo-auto#157`](https://github.com/CarlosVergaraChile/coipo-auto/issues/157) (`request_id: coipo-antigravity-role-20261212`)  
**Rol permanente:** Agente de integración tecnológica y ejecución local autorizada de COIPO–JARVIS (subordinado a la priorización de Carlos Vergara del Río y coordinación JARVIS, reutilizando herramientas nativas y `coipo-mailbox-v1` sin crear nuevos orquestadores).  
**Fecha de corte:** `2026-12-12`

---

## 1. Arquitectura Verificada COIPO–JARVIS y Estado de Salud

| Componente | Destino / Canal | Estado verificado (`2026-12-12`) | Observación técnica |
|---|---|---|---|
| **Frontend JARVIS** | `https://carlosvergaradelrio.online/jarvis/` (Hostinger, flujo `pmoa-jarvis-deploy.yml`) | **HTTP 200 OK** (`5.635` bytes, `text/html`) | La etiqueta autorizada `pmoa:production-approved` en un PR integrado inicia el despliegue; se valida el SHA de `main` y se conserva la protección del entorno. |
| **Backend JARVIS** | `https://jarvis-backend-3x2dlbf2pa-uc.a.run.app` (`us-central1`, workflow `jarvis-cloudrun-deploy.yml`) | **HTTP 200 OK** (`/health` -> `ok: true`, `service: jarvis-v0.2`, `gemini_configured: true`, `auth_configured: true`, `github_connected: true`, `claude/openai/deepseek/google_drive: true`, `perplexity: false`) | Respeta política de congelamiento de Perplexity hasta `2026-12-19`. |
| **Repositorio fuente de verdad** | `CarlosVergaraChile/coipo-auto` + buzón `coipo-mailbox-v1` (`pmoa/agent_mailbox.py`) | **Activo (`main` con PRs `#146–#158` integrados)** | Acceso GitHub verificado vía Git Credential Manager (`git ls-remote origin HEAD` -> `0`). |
| **Continuidad y Bibliotecaria** | `pmoa/continuity.py` + `pmoa/bibliotecaria.py` | **Integrados en `main` (`PR #154`, `PR #158`)** | Respaldos SHA-256 verificados en restauración + conversión `.xlsx/.csv/.docx/.pptx/.pdf` sin alterar originales. |
| **Ollama local** | `http://127.0.0.1:11434` (`qwen3:4b`, `qwen2.5:1.5b`) | **Activo solo loopback** | Extracción/QA JSON acotada respaldada por validadores deterministas (`pmoa/ollama_guardrails.py`). |
| **Automatizaciones locales** | Sidecars cron `COIPO Mailbox Coordinator` (`0 9,12,15,18,21 * * *`) y `COIPO Daily Review` (`30 21 * * *`) | **Configuradas en Windows (`agy 1.5.30`)** | Operando bajo cuota base Google AI Pro (`useG1Credits: false`). |

---

## 2. Conciliación de Encargos y Repositorios (Sin Duplicación)

- **Cerrados e integrados en `main` (`coipo-auto`):**
  - `#121` (`PR #137` + `#146`), `#127` (`PR #145` + `#146`), `#130` (`PR #148` DEIS HEC `111101` + `#156` bibliotecas Chile/Gemini v4), `#134` (`PR #147`), `#135` (`PR #144` + `#146`), `#138`/`#140` (`PR #142` + `#146`), `#139` Codex (`PR #143` + `#146`), `#141` (`PR #149`, `#153`), continuidad (`PR #154`), ingesta corte (`PR #156`) y `Bibliotecaria` (`PR #158`).
- **PRs abiertos / retenidos vigentes:**
  - `coipo-auto#155` (`gemini/150-coipo-archive-guideline` — encargo `#150` archivado en `1Ts7iBym-A5w8POP-hktKrabGTUjlvnNY`), `coipo-auto#119` (JARVIS PR retenido por deploy/secreto `JARVIS_SIGNING_SECRET`), `ingenieriadegestion-web#2` (retenido frente a portada `index.html`).
  - Encargos externos pendientes de canal o contraparte: `#123` (modelos externos sin daemon), `#129`/`#136` (ejecución Linux `scipy`/`ortools`/`simpy` de las `40` pruebas normalizadas de Claude en `docs/standards/Claude_matriz_40_normalizada.csv`), `#151` (Codex).
- **Repositorios satélites de producto (`main` consolidados el `2026-12-12` sin despliegues):**
  - `healtheye-lab/main` (`3cf8f32` — PRs `#37 -> #36 -> #31..#35 -> #38 -> #39`, con `/healtheye/` intacto y `F1–F9` resueltos).
  - `ingenieriadegestion-web/main` (`f4c1151` — PR `#5 -> #4 -> #3`, `index.html` intacto).
  - `AquaEye/main` (`d9932ea` — PR `#5 -> #4`), `QxFlow/main` (`1420ba4` — PR `#1, #2, #3`).
- **Exclusiones permanentes:** repositorios de Carlos Solar y propiedad incierta, **MOP suspendido**, envío de correos y gastos adicionales prohibidos sin autorización humana.

---

## 3. Matriz de Credenciales, Secretos y Permisos (Solo Nombres/Referencias, Cero Valores)

| Mecanismo / Nombre de secreto | Ámbito / Uso | Estado observado en este host | Acción humana si se requiere ampliar alcance |
|---|---|---|---|
| **Git Credential Manager (`git`)** | Operaciones Git/API sobre repositorios `CarlosVergaraChile/*` | **Verificado operativo** (`ls-remote` ok) | Ninguna requerida para operación actual. |
| **Google Antigravity OAuth (`gdrive`, `gmail`, `gdocs`, `gsheets`, `gslides`)** | Lectura/ordenamiento Drive y lectura Gmail (`carlosvergarachile@gmail.com`) | **Verificado operativo** | Mantener permisos de envío de correos desactivados salvo autorización explícita. |
| **GitHub CLI (`gh`)** | CLI opcional `gh issue/pr` | **No autenticado** en `gh auth status` (`C:\Program Files\GitHub CLI\gh.exe`) | Opcional: ejecutar `gh auth login` localmente solo si se desea usar `gh` en vez de GCM. |
| **`gcloud` CLI / Google Secret Manager (`GCP_SA_KEY`, `JARVIS_SIGNING_SECRET`, `JARVIS_ACCESS_TOKEN`)** | Administración directa Cloud Run `jarvis-backend` / secretos GCP | **`gcloud` no instalado en este Windows** (solo lectura HTTP a `jarvis-backend` disponible) | No instalar ni rotar sin necesidad; para deploys futuros usar secretos ya configurados en GitHub Actions Environments o autorizar `gcloud` aparte. |
| **Hostinger SSH (`JARVIS_HOSTINGER_SSH_KEY`, variables `JARVIS_HOSTINGER_*`)** | Despliegue producción Hostinger vía `pmoa-jarvis-deploy.yml` | **No accesible desde este entorno local** (correcto por aislamiento) | Configurado exclusivamente en entorno protegido `hostinger-production` de GitHub Actions. |
| **APIs pagas (`GEMINI_API_KEY`, `OPENAI_API_KEY`, etc.)** | Uso fuera de suscripción | **No configuradas por política** | Mantener sin `GEMINI_API_KEY` (`useG1Credits: false`). |

---

## 4. Memoria Documental Privada (`COIPO - Carpeta Única 2026`)
- Carpeta madre organizada en Drive (`1gnE9Yt0c6yikgNCTieZPd8sLLZXiVjMH`) con índice maestro (`INDICE_COIPO.md`), `06_Biblioteca_Convertida` (`7/7` conversiones `COMPLETA` vía `pmoa/bibliotecaria.py`) y `05_Correo_y_Evidencia` con cruces privados LinkedIn/Gmail (nunca copiados a GitHub).
