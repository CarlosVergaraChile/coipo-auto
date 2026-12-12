# Auditoría de Contraste — `COIPO_Biblioteca_Datos_Reales_Chile_v1`

**Archivo fuente:** `COIPO_Biblioteca_Datos_Reales_Chile_v1.zip` (`SHA-256` `dbdca002d93b3e154d24cd2d02bbbc1d21ec07fffc6a24e3a32642f5cb2d939f`)  
**Fecha de auditoría:** `2026-12-12` (`gemini/ingest-bundle-20261212`)

---

## 1. Tres Hallazgos Críticos de Auditoría (Correcciones Obligatorias)

1. **Error de código DEIS en `datasets/csv/01_hospitales_chile_hec.csv` (`109101` vs `111101`):**
   - El archivo `01_hospitales_chile_hec.csv` (y su homólogo JSON) asigna `codigo_deis = 109101` al **Hospital El Carmen Dr. Luis Valentín Ferrada (Maipú)**.
   - La verificación oficial contra el portal DEIS / MINSAL ejecutada en `coipo-auto` PR `#148` (`pmoa/hec_public_data.py`, `establecimientos_20261208.csv`) demostró que el código DEIS real del **Hospital El Carmen de Maipú** es **`111101`** (Servicio de Salud Metropolitano Central), mientras que `109101` corresponde a otro establecimiento (Servicio de Salud Metropolitano Norte).
   - **Regla aplicada:** se conserva intacto el CSV original bajo `docs/data-library/chile-v1/` para trazabilidad del corte recibido, pero **`111101` es el código canónico obligatorio** en `docs/data-library/catalog.json` y cualquier cruce futuro debe corregir `109101 -> 111101` antes de alimentar `HealthEye` o `QxFlow`.

2. **Mezcla de vertical `AquaEye` vs. `Sanitarias (SISS)`:**
   - Tanto `datasets/csv/02_empresas_sanitarias_siss.csv` como las pruebas `AQ-*` del estándar de Claude tratan el dominio de **empresas sanitarias urbanas (SISS / Aguas Andinas)** y balances hidráulicos.
   - Sin embargo, el repositorio activo `CarlosVergaraChile/AquaEye` implementa exclusivamente simulación/decisión económica para **acuicultura/salmonicultura** (FCR, mortalidad, caligus, biomasa, EBITDA).
   - **Regla aplicada:** mantener separados los datasets `02_empresas_sanitarias_siss` (uso exclusivo para un eventual vertical **Sanitarias / Hidráulico**) de `AquaEye` (acuicultura: Sernapesca / FAO FishStat).

3. **Suspensión comercial del MOP y verificación TLS primaria:**
   - El dataset `03_concesiones_viales_mop.csv` y los enlaces `Diptico_SNS_2026_03.pdf` / `Diptico_SATA_2026_01.pdf` se incorporan **únicamente como referencia estadística histórica**. Todo acercamiento comercial con el **MOP continúa SUSPENDIDO** por instrucción explícita de Carlos.
   - Adicionalmente, al sondear en vivo las URLs del paquete con verificación TLS estricta (sin deshabilitar certificados), `concesiones.mop.gob.cl` falló validación de cadena (`self-signed certificate in certificate chain`), por lo que sus cifras quedan rotuladas `PENDIENTE_VERIFICACION_PRIMARIA` hasta validar su origen oficial completo.

---

## 2. Resultados Reales de Sondeo HTTPS con TLS Verificado (`pmoa/evidence/bundle-20261212/url-verification.json`)

| ID Fuente | URL oficial | Resultado HTTP/TLS | Tamaño / SHA-256 | Estado |
|---|---|---|---|---|
| `HEC_CUENTA_2026` | `https://www.hospitalelcarmen.cl/hec/wp-content/uploads/2026/07/CUENTA-FINAL-2026.pdf` | **`HTTP 200 OK`** | `21.298.127` bytes (`08e66189...`) | **Verificada en línea** |
| `SISS_INFORME_2025` | `https://www.siss.gob.cl/589/articles-23735_recurso_1.pdf` | **`HTTP 200 OK`** | `15.705.088` bytes (`654e05eb...`) | **Verificada en línea** |
| `CORREOS_EEFF` | `https://www.correos.cl/web/correos-transparente/estado-financiero` | **`HTTP 200 OK`** | `288.179` bytes (`6f291b8f...`) | **Verificada en línea** |
| `CORREOS_DOTACION` | `https://www.correos.cl/web/correos-transparente/dotaci%C3%B3n-y-remuneraciones` | **`HTTP 200 OK`** | `15.091` bytes (`faf5076c...`) | **Verificada en línea** |
| `MOP_SNS_2026_03` | `https://concesiones.mop.gob.cl/uploads/sites/4/2026/05/Diptico_SNS_2026_03.pdf` | **Error TLS** (`self-signed certificate in certificate chain`) | — | **`PENDIENTE_VERIFICACION_PRIMARIA`** |
| `MOP_SATA_2026_01` | `https://concesiones.mop.gob.cl/uploads/sites/4/2026/03/Diptico_SATA_2026_01.pdf` | **Error TLS** (`self-signed certificate in certificate chain`) | — | **`PENDIENTE_VERIFICACION_PRIMARIA`** |
