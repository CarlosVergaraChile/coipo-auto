# Simplificación de workflows — 2026-12-15

Rama: `recovery/2026-12-15-simplify-workflows`
Base: `main` en `d87f3d3`

## Criterio

Se revisaron los 26 workflows de `.github/workflows/`. Muchos tenían su última ejecución el **2026-12-11 22:06:44 UTC** (un push masivo que modificó varios archivos de workflows). Desde entonces ha habido varios merges a `main` (incluidos PR #211, #212, #213) y esos workflows **no se han vuelto a disparar**, porque su trigger `push` está filtrado a rutas específicas (`paths: ['.github/workflows/<archivo>.yml']`) o a ramas antiguas (`coipo/*`).

Por lo tanto, no son ruido activo, pero sí conviene simplificarlos para que no se disparen accidentalmente si alguien edita el archivo del workflow o si se resucita una rama antigua.

## Decisión

Para los 14 workflows listados abajo se elimina el trigger `push:` y se deja `workflow_dispatch:` (manual). En `portfolio-optimizer.yml` se deja también `pull_request:` para seguir validando cambios en `pmoa/portfolio_optimizer.py`.

| Workflow | Último run | Runs en 30 días | Decisión |
|---|---|---|---|
| openrem-api.yml | 2026-12-11 | 5 | quitar push, dejar manual |
| openrem-csv.yml | 2026-12-11 | 5 | quitar push, dejar manual |
| openrem-query.yml | 2026-12-11 | 5 | quitar push, dejar manual |
| openrem-production.yml | 2026-12-11 | 4 | quitar push, dejar manual |
| openrem-discovery.yml | 2026-12-11 | 4 | quitar push, dejar manual |
| openrem-extract.yml | 2026-12-11 | 4 | quitar push, dejar manual |
| claude-smoke.yml | 2026-12-11 | 5 | quitar push, dejar manual |
| gemini-smoke.yml | 2026-12-11 | 5 | quitar push, dejar manual |
| efrain-research.yml | 2026-12-11 | 5 | quitar push, dejar manual |
| img01-gemini.yml | 2026-12-11 | 5 | quitar push, dejar manual |
| openhands-preflight.yml | 2026-12-11 | 2 | quitar push, dejar manual |
| openhands-runtime.yml | 2026-12-11 | 1 | quitar push, dejar manual |
| portfolio-optimizer.yml | 2026-12-11 | 2 | quitar push, mantener pull_request y manual |
| paperclip-bootstrap.yml | 2026-12-11 | 1 | quitar push, dejar manual |

No se tocan los workflows activos (jarvis-cloudrun-deploy, pmoa-jarvis-deploy, pmoa-orchestrator, jarvis-mailbox, pmoa-routing-v12-tests, pmoa-router, coipo-maintenance, pmoa-healtheye-visual-deploy, pmoa-auto-merge, jarvis-self-improve, coipo-credential-preflight) ni los que ya son solo `workflow_dispatch` (paperclip-integration, pmoa-hostinger-deploy).

## Reversibilidad

Para revertir un workflow, basta con volver a añadir el bloque `push:` en su sección `on:` (con los filtros originales `paths` o `branches`). No se borró ningún archivo.

## Evidencia

- `git diff --stat` muestra 14 archivos modificados, 32 líneas borradas.
- Todos los `push:` eliminados corresponden a los 14 workflows listados.
- No se modificó ningún workflow activo ni `pmoa-healtheye-visual-deploy.yml`.
