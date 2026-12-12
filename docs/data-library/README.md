# Biblioteca de Datos Públicos COIPO (Catálogo Verificado)

**Fuentes de consolidación:** `COIPO_Biblioteca.xlsx` (SHA-256 `7fa1262caf0dd6f33047f3ac42330f0db3c536446e900167e6f8ca68029a19d9`, pestañas `Fuentes` y `Contraste`) + recuperación oficial verificada de **PR `#148`** (`CarlosVergaraChile/coipo-auto#148`, rama `origin/gemini/130-hec-official-data`, `pmoa/hec_public_data.py`, `pmoa/evidence/issue-130/hec-public-data-report.md`, CI run `49028632169`).  
**Catálogo estructurado:** [`catalog.json`](./catalog.json).

---

## 1. Regla de separación estricta: datos públicos vs datos reservados / sintéticos

1. **Separación obligatoria de planos:** Todo dataset listado en esta biblioteca pertenece exclusivamente a portales públicos oficiales (`datos.gob.cl`, `deis.minsal.cl`, `repositoriodeis.minsal.cl`, `www.minsal.cl`, o fuentes públicas externas pendientes de verificación). **Cero archivos clínicos, cero PII/RUT/RUN, cero fichas clínicas, cero datos reservados de clientes y cero mezclas con escenarios sintéticos** (cumplimiento Ley N° 20.584 y Ley N° 21.719).
2. **Invariantes técnicos heredados de `pmoa/hec_public_data.py` (PR `#148`):**
   - **Sin listas negras globales de establecimientos:** El filtrado por establecimiento objetivo (p. ej. HEC `111101`) nunca bloquea ni contamina establecimientos pares válidos (verificado explícitamente con `109101` Hospital Dr. Roberto del Río: `943` filas REM20 observadas en `--probe-online`).
   - **Separación explícita de métricas:** Nunca confundir `camas_dotadas` (dotación SNSS) con `camas_disponibles` (REM20 `PROMEDIO_CAMAS_DISPONIBLE`), ni `pabellones_electivos_dotados` (`21220100 Col01`) con `pabellones_electivos_activos` (`Col03`), ni `metas` con `observaciones`.
   - **TLS obligatorio y escritura atómica:** Descargas oficiales únicamente vía `ssl.create_default_context()` verificando certificado y hostname, sin omitir ni evadir CAPTCHAs/retos anti-bot (`wp-json/` Cloudflare 403 excluido), y actualizaciones atómicas con código de salida distinto de cero ante fallas.
3. **Licencias pendientes de confirmación para redistribución:** Conforme a `COIPO_Biblioteca.xlsx`, todas las fuentes mantienen estado `"Licencia por confirmar antes de redistribuir"`; se autoriza la trazabilidad por URL, fecha y SHA-256 sin redistribuir copias masivas fuera de las condiciones legales aplicables.

---

## 2. Resumen consolidado de las 10 fuentes públicas (`COIPO_Biblioteca.xlsx` + PR `#148`)

| # | Producto(s) | Fuente / Institución | Período | Estado de verificación | Artefactos y SHA-256 verificados (PR `#148`) |
|---|---|---|---|---|---|
| **1** | `HealthEye / QxFlow` | **REM20** · `DEIS · MINSAL` (`datos.gob.cl`) | `2024–2026` parcial | **VERIFICADO (PR `#148`)** | `indicadores_rem20_20261125.csv` (`27.625.935` bytes, SHA-256 `355540c029d1ba139f5e5abbca702ef68840635f2f08b83a7257a20272d81085`, idéntico bit a bit a `healtheye-lab` PR `#32`); `diccionario-rem20.xlsx` (`31.584` bytes, SHA-256 `6feebecdce70cf9f850054c37d07a292183747d9df1323084d15abf97be26c9a`); libros XLSX DEIS `2024` (`4c4578b81f87c4ea85086750815ea05903bd12b6fca1ec78529ce9f27ee9e06f`), `2025` (`71e3a3a7c035eeb624162635ca8f4ea2fa24e5e47061c91b554e3e1278284d5c`) y `Oct 2026` (`cbd1f10ec2607688e45e2bca666ac2be86c2943425b4d8bbaae6f3a58d721d98`). `408` filas HEC (`111101`). |
| **2** | `QxFlow / HealthEye` | **REM A21 (`SERIE_REM_2024.zip`)** · `DEIS · MINSAL` | `2024` | **VERIFICADO PARCIALMENTE (PR `#148` Range 206)** | `SERIE_REM_2024.zip` (`245.710.315` bytes zip, `Last-Modified: Mon, 04 Aug 2025 19:43:23 GMT`); `Datos/SerieA2024.csv` transmitido por rango (`6.559.081` líneas; `209` filas HEC `111101` A21; `52` filas `109101`). SHA-256 de ZIP completo pendiente al usarse streaming parcial. |
| **3** | `QxFlow / HealthEye` | **REM A21 (`SERIE_REM_2025.zip`)** · `DEIS · MINSAL` | `2025` | **VERIFICADO PARCIALMENTE (PR `#148` Range 206)** | `SERIE_REM_2025.zip` (`154.998.562` bytes zip, `Last-Modified: Thu, 22 Oct 2026 15:03:40 GMT`); `Datos/SerieA2025.csv` (`7.127.194` líneas; `176` filas HEC `111101` A21; `48` filas `109101`). SHA-256 de ZIP completo pendiente. |
| **4** | `QxFlow / HealthEye` | **REM A21 (`SERIE_REM_2026.zip`, preliminar)** · `DEIS · MINSAL` | `2026` (ene–oct) | **VERIFICADO PARCIALMENTE (PR `#148` Range 206)** | `SERIE_REM_2026.zip` (`126.664.448` bytes zip, `Last-Modified: Tue, 24 Nov 2026 16:32:43 GMT`); `Datos/SerieA2026.csv` (`6.175.879` líneas; `161` filas HEC `111101` A21; `40` filas `109101`). |
| **5** | `HealthEye` | **Dotación de camas (`2010–2025` SNSS)** · `DEIS · MINSAL` | `2010–2025` | **VERIFICADO (PR `#148`)** | `Dotación de camas 2010-2025 Establecimientos Pertenecientes al SNSS_01-12-2025.xlsx` (`179.409` bytes, `Last-Modified: Mon, 01 Dec 2025 19:56:00 GMT`, SHA-256 `9f4257b69c6f5370a3ac5b6ad8ecbfef85ac071e09416c6f8623b063750bfac8`). Confirma `451` camas dotadas HEC en `2024` y `2025`; no hay libro `2026` publicado al `2026-12-12`. |
| **6** | `HealthEye / QxFlow` | **Establecimientos vigentes** · `DEIS · MINSAL` (`datos.gob.cl`) | Corte `2026-12-08` | **VERIFICADO PARCIALMENTE (PR `#148`)** | `establecimientos_20261208.csv` (`5.888` líneas, HTTP 200); códigos `111101` (SSMC) y `109101` (SSMN) verificados. SHA-256 binario pendiente de registro al persistir copia local. |
| **7** | `AquaEye` | **Anuario estadístico** · `Sernapesca` | Edición por confirmar | **`POR VERIFICAR (descarga, licencia y SHA-256 pendientes antes de incorporar al producto)`** | URL raíz `https://www.sernapesca.cl/`. No permite estimar FCR por centro. |
| **8** | `AquaEye` | **Producción acuícola** · `FAO FishStat` | Último año por verificar | **`POR VERIFICAR (descarga, licencia y SHA-256 pendientes antes de incorporar al producto)`** | URL `https://www.fao.org/fishery/en/collection/aquaculture`. Solo contraste nacional; no deducir margen ni precio contractual. |
| **9** | `PostalEye` | **Censo 2024** · `INE Chile` | `2024` | **`POR VERIFICAR (descarga, licencia y SHA-256 pendientes antes de incorporar al producto)`** | URL `https://censo2024.ine.gob.cl/resultados/`. Mide demanda potencial (habitantes/hogares/viviendas), no mide envíos postales. |
| **10** | `PostalEye` | **Postal Statistics** · `Unión Postal Universal (UPU)` | Año por confirmar | **`POR VERIFICAR (descarga, licencia y SHA-256 pendientes antes de incorporar al producto)`** | URL `https://www.upu.int/en/Universal-Postal-Union/Activities/Research-Publications/Postal-Statistics`. Verificar cobertura Chile y alcance del operador; sin SLA por ruta. |

---

## 3. Reglas de uso y advertencias de `COIPO_Biblioteca.xlsx` (`Contraste`)

- **REM20 vs Dotación vs REM A21:** Separar siempre áreas funcionales y meses en REM20 (`408` filas HEC = `2024–2026` en todas las áreas; no extrapolar Área `404` al hospital completo). En REM A21, el recuento de filas (`209`, `176`, `161`) corresponde a registros de formulario por prestación/mes y **no equivale al número de cirugías**.
- **Endpoints DEIS con bloqueo técnico conocido (PR `#148`):** `https://deis.minsal.cl/wp-json/` devuelve HTTP 403 Cloudflare (`"Just a moment..."`) y `https://repositoriodeis.minsal.cl/` raíz devuelve HTTP 403; utilizar únicamente los endpoints directos CKAN (`datos.gob.cl`), NinjaTables AJAX (`/deisajax`) y URLs directas en `repositoriodeis.minsal.cl` sin evadir retos Cloudflare.
- **Fuentes `POR VERIFICAR` (`AquaEye` / `PostalEye`):** Ninguno de los 4 datasets (`Sernapesca`, `FAO FishStat`, `INE Censo 2024`, `UPU Postal Statistics`) puede declararse integrado ni calibrado en producción hasta completar descarga reproducible, revisión de licencia de redistribución, esquema de columnas y registro SHA-256 en `catalog.json`.
