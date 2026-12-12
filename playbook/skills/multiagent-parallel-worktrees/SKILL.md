---
name: multiagent-parallel-worktrees
description: >-
  Use this skill when running two or more independent COIPO tasks in parallel
  across isolated `git worktree` branches with zero file overlap, strict branch
  protection, and deterministic SHA-256 P3 evidence.
---

# Multi-Agent Parallel Worktrees & P3 Evidence

Procedimiento para ejecutar múltiples encargos independientes de forma simultánea mediante `git worktree`, evitando colisiones entre agentes (`Codex`, `Gemini`, `Antigravity`) y garantizando trazabilidad P3 determinista según `AGENTS.md`.

## Cuándo aplicar esta receta

- Existen 2 o más Issues independientes que pueden avanzar en paralelo sin editar los mismos archivos (por ejemplo, en el ciclo COIPO actual: `#139` en `codex/139-agent-heartbeat`, `#135` en `gemini/135-ollama-guardrails` y `#127` en `gemini/127-live-playbook`, junto con `#138`/`#140` en `gemini/138-140-autonomy-p0`).
- Se necesita aislar dependencias, pruebas y evidencia sin ensuciar el árbol principal ni trabajar sobre `main`.

## Reglas invariantes de aislamiento

1. **Partición disjunta de archivos antes de iniciar:** asignar explícitamente a cada rama/worktree los directorios o archivos que posee. Ningún agente modifica archivos fuera de su alcance declarado ni dentro del worktree de otro agente.
2. **Prohibido trabajar sobre `main`:** cada worktree parte desde `origin/main` en una rama dedicada `<agente>/<issue>-<slug>`.
3. **Sin `git push --force` ni fusión automática:** la integración ocurre vía PR hacia `main` y aprobación humana (`pmoa:approved`).

## Procedimiento operativo

1. **Inspeccionar estado actual antes de crear worktrees:**
   ```powershell
   git fetch origin
   git worktree list
   ```
2. **Crear worktree aislado por encargo desde `origin/main`:**
   ```powershell
   git worktree add "<ruta-worktree>" -b "<agente>/<issue>-<slug>" origin/main
   ```
   - Ejemplo observado en este ciclo: `wt-127` en rama `gemini/127-live-playbook` con alcance exclusivo en `playbook/` y `pmoa/evidence/issue-127/`.
3. **Ejecutar verificaciones locales dentro del propio worktree:**
   - Correr únicamente pruebas y linters locales aplicables sin modificar archivos de otros encargos ni ejecutar código externo no revisado.
   - Comprobar con `git status --short` que solo aparecen archivos dentro de la partición autorizada.
4. **Generar evidencia P3 determinista en `pmoa/evidence/issue-<N>/`:**
   - Documentar alcance, verificaciones reales ejecutadas, requisitos y limitaciones observadas.
   - Calcular los hashes SHA-256 reales de todos los artefactos entregables (sin usar LLMs) y guardarlos en `pmoa/evidence/issue-<N>/SHA256SUMS.txt` con formato estándar `<sha256_hex_minusculas>  <ruta/relativa>`:
     ```powershell
     python -c "import hashlib, pathlib; files = sorted([p for p in pathlib.Path('playbook').rglob('*') if p.is_file()] + [pathlib.Path('pmoa/evidence/issue-127/catalog-verification.md')]); print('\n'.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.as_posix()}' for p in files))"
     ```
5. **Validar hashes antes de entregar o proponer PR:**
   - Recalcular y comparar los hashes contra `SHA256SUMS.txt` tras la última edición.
   - Registrar el commit correspondiente y dejar los worktrees intactos hasta que el PR sea revisado; limpiar después con `git worktree remove <ruta>` y `git worktree prune`.

## Verificación

- `git worktree list` muestra ramas y directorios distintos por encargo paralelo.
- `git status --short` dentro de cada worktree no muestra archivos modificados fuera de la partición asignada.
- Cada archivo listado en `pmoa/evidence/issue-<N>/SHA256SUMS.txt` coincide bit a bit con su SHA-256 actual tras la edición final.
