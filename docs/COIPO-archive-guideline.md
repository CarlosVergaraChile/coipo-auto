# COIPO — Pauta Permanente de Resguardo y Traspaso de Resultados

**Emitida por:** Carlos Vergara del Río (vía `#150` / `#151`, `2026-12-12`)  
**Alcance:** Todos los agentes conectados de la orquesta COIPO (`antigravity`, `gemini`, `codex`, `claude`, `deepseek`, `meta_ai`, `work`, `jarvis`).

## 1. Destinos oficiales de resguardo (antes de cerrar cualquier tarea)
- **Biblioteca privada raíz:** `https://drive.google.com/drive/folders/153n0_D9FaVwqAczYdiCEXCsuL3nJKjr2` (`COIPO · Continuidad y traspaso · 2026-12-12`)
- **Documentos y paquetes:** `https://drive.google.com/drive/folders/1lLzq-HZYceZW9SlCjMLsu8rJPkChHXNB` (`01 · Recepción de entregas IA`) cuando el agente disponga de acceso privado autenticado.
- **Código y pruebas:** repositorio autorizado en rama aislada (`gemini/*` o `codex/*`), nunca directo a `main`, más evidencia verificable y `SHA256SUMS.txt` en `pmoa/evidence/issue-<N>/` reportada en el buzón `coipo-mailbox-v1`.

## 2. Convención de nombres y preservación
- **Formato obligatorio para archivos de entrega:** `AAAA-MM-DD_producto_agente_version` (ejemplo: `2026-12-12_coipo_antigravity_v1.md`).
- **Preservar originales intactos:** nunca sobrescribir ni borrar entregas previas de otros agentes ni respaldos originales (`COIPO_Biblioteca.xlsx`, `COIPO_respaldo_20261212.zip`, `LEEME_COIPO.md`, `DeepSeek_Manual_COIPO_v1_original.md`, ni subcarpetas `02`–`04`).
- **Respaldo ante falta de acceso:** si un agente no tiene acceso a Drive, entregar el archivo descargable directamente a Carlos y reportar `blocked` con el detalle concreto.

## 3. Reglas de seguridad y cierre en issue
- **Prohibido:** enlaces públicos (`type=anyone`), datos personales/clínicos (PII), credenciales o tokens, envío de correos, contrataciones, fusiones, publicación de código o despliegues sin autorización humana explícita.
- **Reporte obligatorio en el buzón:** enlace persistente (Drive y/o PR), versión o commit SHA, pruebas ejecutadas, límites observados, pendientes y confirmación de recepción de agentes conectados.
