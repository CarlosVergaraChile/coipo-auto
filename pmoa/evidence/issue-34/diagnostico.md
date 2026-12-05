# Diagnóstico de estructura PMOA · Issue #34

- Base remota revisada: `59ce590677da93d49ef7d104e5c5e505489119d0`.
- Estructura local revisada: `.github/workflows/`, `pmoa/scripts/`, `pmoa/tests/`, `pmoa/schema/`, `pmoa/state/` y `docs/`.
- Auditoría estática: 12 archivos Python de PMOA procesados con `ast.parse` sin errores.
- Acceso de solo lectura a GitHub. Sin consultas a Hostinger ni a proveedores LLM.

## Workflows observados en GitHub

- `.github/workflows/claude-smoke.yml` · `active`
- `.github/workflows/efrain-mle-direct.yml` · `active`
- `.github/workflows/efrain-research.yml` · `active`
- `.github/workflows/gemini-smoke.yml` · `active`
- `.github/workflows/img01-gemini.yml` · `active`
- `.github/workflows/openrem-api.yml` · `active`
- `.github/workflows/openrem-csv.yml` · `active`
- `.github/workflows/openrem-discovery.yml` · `active`
- `.github/workflows/openrem-extract.yml` · `active`
- `.github/workflows/openrem-production.yml` · `active`
- `.github/workflows/openrem-query.yml` · `active`
- `.github/workflows/pmoa-hostinger-deploy.yml` · `active`
- `.github/workflows/pmoa-orchestrator.yml` · `active`
- `.github/workflows/pmoa-router.yml` · `active`

## Capacidades y configuración

- El workflow usa el token efímero `github.token` con lectura de contenido y escritura de Issues.
- Secretos referenciados por nombre: `GEMINI_API_KEY`, `HOSTINGER_API_TOKEN`, `OPENAI_API_KEY`.
- La API de inventario de secretos devolvió HTTP 403 a esta integración. Su presencia en el repositorio queda sin verificar.
- La comprobación en ejecución registra disponibilidad booleana. La evidencia carece de valores de secretos.
- SHA-256 del workflow local propuesto: `370c0f6b1f8c70431283e273eff2caf26be545fe64a130fb1eaa30d4a3c49168`.
