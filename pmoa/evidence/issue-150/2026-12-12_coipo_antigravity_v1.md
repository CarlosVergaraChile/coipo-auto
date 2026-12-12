# 2026-12-12 · COIPO · Antigravity · v1 (Resguardo de Pauta y Estado de Orquesta)

- **Issue:** `https://github.com/CarlosVergaraChile/coipo-auto/issues/150` (`request_id: coipo-archivo-20261212-antigravity`)
- **Rama de código y evidencia:** `gemini/150-coipo-archive-guideline` (en `CarlosVergaraChile/coipo-auto`, sin push directo a `main`, sin merge ni despliegue)
- **Carpeta destino Drive (privada):** `01 · Recepción de entregas IA` (`https://drive.google.com/drive/folders/1lLzq-HZYceZW9SlCjMLsu8rJPkChHXNB`) dentro de `COIPO · Continuidad y traspaso · 2026-12-12` (`https://drive.google.com/drive/folders/153n0_D9FaVwqAczYdiCEXCsuL3nJKjr2`)

## 1. Pauta operativa archivada
1. Guardar todo resultado COIPO antes de cerrar la tarea usando el formato `AAAA-MM-DD_producto_agente_version`.
2. Preservar todos los archivos originales existentes en Drive y en GitHub sin sobrescritura destructiva.
3. Mantener privacidad estricta: sin enlaces públicos, sin PII/datos clínicos, sin credenciales/tokens, sin correos, contrataciones, fusiones ni despliegues sin autorización humana.
4. Registrar en la issue correspondiente: enlace persistente, versión o SHA, pruebas realizadas, límites, pendientes y confirmaciones de recepción.

## 2. Estado de transmisión y confirmación de recepción (2026-12-12)
| Agente | Estado de transmisión | Confirmación | Observación verificada |
|---|---|---|---|
| **Antigravity / Gemini** | Transmitido e integrado en `docs/COIPO-archive-guideline.md` | **Confirmada** | Coordinador permanente local (`agy 1.5.30`) + Google Drive (`carlosvergarachile@gmail.com`) |
| **Codex** | Encargo dedicado abierto en `#151` (`coipo-archivo-20261212-codex`) | Pendiente en `#151` | `0` reportes en `#151` al momento de este corte; no se duplica su hilo |
| **Ollama local (`127.0.0.1:11434`)** | Disponible localmente (`qwen3:4b`, `qwen2.5:1.5b`) | Auxiliar sin estado | Modelo local acotado sin buzón persistente propio |
| **DeepSeek** | No disponible localmente | No confirmada | Sin CLI local y `DEEPSEEK_API_KEY` no definida; requiere canal ChatGPT/humano |
| **Meta AI** | No disponible localmente | No confirmada | Canal web externo sin conector automatizado local; requiere relevo ChatGPT/humano |
| **Claude / Work** | No disponibles localmente | No confirmada | Sin CLI/API gratuita (`Claude`) ni daemon en host (`Work`) |
| **Perplexity** | Congelado por política | Diferida | No reactivar hasta reevaluación `2026-12-19` |

## 3. Límites y pendientes
- Los originales previos en `153n0_D9FaVwqAczYdiCEXCsuL3nJKjr2` (`LEEME_COIPO.md`, `COIPO_Biblioteca.xlsx`, `COIPO_respaldo_20261212.zip`, `DeepSeek_Manual_COIPO_v1_original.md`, `2026-12-12_Antigravity_cierre_COIPO.txt`, carpetas `02`–`04`) permanecen intactos.
- La propagación efectiva hacia `DeepSeek` y `Meta AI` queda pendiente de relevo manual o vía ChatGPT por ausencia de canal conectado local en este equipo.
