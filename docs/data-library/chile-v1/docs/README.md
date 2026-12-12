# Biblioteca Reutilizable de Datos Reales — COIPO (Chile)
**Fecha de corte:** 12 de diciembre de 2026  
**Gobernanza epistémica:** Separación estricta entre `REAL`, `ESTIMADO` y `SINTETICO_DEMO`.

## 1. Hallazgos de Continuidad (Encargos previos #125 / #130 y ecosistema COIPO)
- En Google Drive se encontraron únicamente los activos visuales `Doodle -125.jpg` y `Doodle -130.jpg` (sin texto asociado), junto con la arquitectura operativa de **HealthEye v20.2** (`healtheye-app (1).js`, `plantilla_healtheye.csv`), **PostalEye V31** (`PostalEye_V31_Simulador_Operacional_Correos`) y **AquaEye** (`COIPO_00_Estado_Maestro_y_Decisiones_2026-11-12`).
- **Nota crítica sobre AquaEye:** En la documentación COIPO vigente, *AquaEye* está enfocado en acuicultura/salmonicultura; para el dominio de **empresas sanitarias** solicitado, se estructuró el dataset oficial SISS (`02_empresas_sanitarias_siss`) listo para alimentar el motor hidráulico-financiero o un vertical *AquaEye-Sanitarias*.

## 2. Estructura del Paquete
- `datasets/csv/` y `datasets/json/`:
  1. `01_hospitales_chile_hec`: Datos reales de capacidad, costos y auditoría GRD del Hospital El Carmen de Maipú (HEC) + consolidado nacional MINSAL/BCN.
  2. `01b_healtheye_calibracion_hec`: Mapeo directo al `PARAMETER_SCHEMA` de HealthEye v20.2 (`pabellones_dotados=11`, `pabellones_activos=7`, `camas_dotacion_total=451`, `porcentaje_cma=50%`, etc.).
  3. `02_empresas_sanitarias_siss`: Indicadores reales SISS 2025 (cobertura, Agua No Facturada 31,10%, reposición de redes 0,42%, inversiones MM$ 540.474) y Aguas Andinas 2025 (ANF 30,07%, continuidad AP 99,88%, EBITDA MM$ 351.155).
  4. `03_concesiones_viales_mop`: Flujos vehiculares, recaudación en UF/CLP y accidentabilidad real de Sistema Norte-Sur (marzo 2026) y Ruta 5 Santiago-Talca / Acceso Sur (enero 2026 y serie 2022-2026).
  5. `04_logistica_postal_correos` y `04b_postaleye_calibracion`: Ingresos, costos, dotación (3.459–3.720 total; 1.700 carteros), plazos y tarifas oficiales CorreosChile vs parámetros demo de PostalEye V31.
- `schemas/diccionario_variables_v1.json`: Definición de tipos, unidades y reglas de procedencia.
- `scripts/update_coipo_library.py`: Script Python reproducible con verificación SHA-256 y manifiesto de ingesta.
